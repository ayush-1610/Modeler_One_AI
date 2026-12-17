# Modeler One — Scientific Platform Architecture Discovery

**A read-only, evidence-based architectural extraction for an external scientific and software architect.**

| | |
|---|---|
| **Repository** | `Modeler_One_AI` (a private GitHub repository; one integration branch, `main`) |
| **Inspected commit** | `6df04ff5e04474ea1049c39af50a9eaa6b8347a3` — branch `main`, clean working tree, dated 2026-12-15 23:37 +0530 |
| **Document produced** | 2026-12-16 |
| **Product version** | `0.1.0` (workspace root `pyproject.toml:5`; API `info.version` `0.1.0` in `docs/api/openapi.json`). There is no released version and no tag. |
| **Scope of this document** | Discovery and extraction only. No source was modified, no feature implemented, no dependency installed, no workload executed, nothing committed or deployed. This file is the only addition to the repository. |

> **How to read the status labels.** Every consequential claim below carries one of:
> **IMPLEMENTED** (verified by reading the source), **PARTIALLY IMPLEMENTED** (some required capability exists),
> **DOCUMENTED ONLY** (described in documentation, not verified in implementation), **PLANNED** (explicitly a future
> capability), **NOT FOUND** (no implementation evidence), **UNKNOWN** (insufficient evidence).
> In dense tables **PARTIAL** is shorthand for PARTIALLY IMPLEMENTED; §16 adds two table-local values, **FULL**
> and **DECLARATIVE**, because there the question is how completely a *dimension* is represented.
> Citations are repository-relative paths with a symbol and, where it matters, a line number at the inspected commit.
> **To follow one, check that commit out** (`git checkout 6df04ff5`): the line numbers are true of it and of nothing
> else. They were accurate at the time of writing and are expected to drift — the fitting-strategist work (FS-14, §19.5)
> will move `campaign_activities.py` around the very lines §8 and §12 cite most. A citation that no longer matches at a
> later commit means the code moved, not that the reading was wrong.

> **Two warnings that govern everything in this document.**
> 1. **A number is only a PBPK result if real PK-Sim produced it.** The repository ships two software fixtures,
>    `deploy/dev/stub_engine.py` and `deploy/dev/analytical_engine.py`, that emit engine-shaped output without
>    simulating anything. Their output is never presented here as scientific evidence. §6.9 characterises them and
>    §24 states, run by run, which recorded numbers came from PK-Sim.
> 2. **The documentation is in places ahead of the code.** This repository documents intended architecture in detail,
>    and several documented capabilities do not exist. §25.4 is a contradiction register; individual contradictions
>    are flagged in place as `[DOC≠CODE]`.

> **Sanitisation.** No credential, token, key, password, client name or patient data appears in this document.
> All clinical data in the repository that this document references is synthetic: the validation projects are
> generated (`validation/README.md`), the sponsors, CROs and products are invented, and the published models used as
> references are public Open Systems Pharmacology library models.

---

## Table of contents

| § | Section | § | Section |
|---|---|---|---|
| 1 | [Executive summary](#1-executive-summary) | 16 | [Multidimensional scientific project representation](#16-multidimensional-scientific-project-representation) |
| 2 | [Product vision and current scientific scope](#2-product-vision-and-current-scientific-scope) | 17 | [Application-specific capability matrix](#17-application-specific-capability-matrix) |
| 3 | [Current architecture](#3-current-architecture) | 18 | [Reusable scientific activity inventory](#18-reusable-scientific-activity-inventory) |
| 4 | [Repository and implementation map](#4-repository-and-implementation-map) | 19 | [Hypothesis-driven modeling readiness](#19-hypothesis-driven-modeling-readiness) |
| 5 | [End-to-end user journey](#5-end-to-end-user-journey) | 20 | [Parameter intelligence readiness](#20-parameter-intelligence-readiness) |
| 6 | [Scientific engine integration](#6-scientific-engine-integration) | 21 | [Dynamic orchestration readiness](#21-dynamic-orchestration-readiness) |
| 7 | [Scientific computation inventory](#7-scientific-computation-inventory) | 22 | [Application-aware user experience readiness](#22-application-aware-user-experience-readiness) |
| 8 | [Parameter identification and fitting architecture](#8-parameter-identification-and-fitting-architecture) | 23 | [Existing integration contracts](#23-existing-integration-contracts) |
| 9 | [Scientific data dictionary](#9-scientific-data-dictionary) | 24 | [Representative end-to-end project traces](#24-representative-end-to-end-project-traces) |
| 10 | [Existing project lifecycle](#10-existing-project-lifecycle) | 25 | [Confirmed gaps, blockers and risks](#25-confirmed-gaps-blockers-and-risks) |
| 11 | [Existing MAP architecture](#11-existing-map-architecture) | 26 | [Reusable architectural foundations](#26-reusable-architectural-foundations) |
| 12 | [Existing RUN architecture](#12-existing-run-architecture) | 27 | [Unresolved product and scientific questions](#27-unresolved-product-and-scientific-questions) |
| 13 | [Agent inventory and interaction architecture](#13-agent-inventory-and-interaction-architecture) | 28 | [Source-code evidence appendix](#28-source-code-evidence-appendix) |
| 14 | [Scientific knowledge and evidence infrastructure](#14-scientific-knowledge-and-evidence-infrastructure) | 29 | [Glossary](#29-glossary) |
| 15 | [Scientific quality and regulatory governance](#15-scientific-quality-and-regulatory-governance) | — | [Inspection coverage register](#inspection-coverage-register) |

---

## 1. Executive summary

### 1.1 What this product is

Modeler One is a **single-tenant-capable, web-delivered platform that automates the development of physiologically
based pharmacokinetic (PBPK) models on the Open Systems Pharmacology engine**, with the explicit goal of producing a
model package a regulator can review. It is not a PBPK simulator: it drives PK-Sim (via the `ospsuite` R package, in a
pinned Linux container or a pinned server installation) as a hash-verified subprocess, and adds around it the things a
regulatory PBPK submission needs and PK-Sim does not provide — a controlled parameter record, a pre-specified and
signed analysis plan, a deterministic calibration loop with documented diagnostics, acceptance criteria tiered by ICH
M15 model risk, a hash-chained audit trail, electronic signatures, and a reproducible submission bundle.

The platform's own description of its operating procedure is a committed, SME-governed standard, **MS-01**
(`docs/PBPK_MODELING_WORKFLOW.md`, 504 lines, a locked file). The product executes that standard.

### 1.2 The ten findings that matter most to an architect

1. **MAP means Modeling Analysis Plan, and it is real.** `packages/pbpk-domain/src/pbpk_domain/campaign/map.py`
   (712 lines, locked) generates a frozen, content-hashed, signable plan **deterministically from the CPF, the study
   catalogue, the data split, the question of interest and the model-risk tier** — with no LLM in the path. Signing
   binds a SHA-256 of the plan's substance; revising it supersedes the old version and invalidates campaigns bound
   to it. **IMPLEMENTED.** §11.

2. **MAP governs scientific strategy *and* maps data to computational inputs — but the strategy is MS-01's, not the
   project's.** The per-stage permitted fit candidates, branches and round limits come from a module-level constant
   `STAGE_PLAN` (`map.py:45-82`) that is the same for every project. What varies per project is which stages are
   planned at all, which studies each simulates, the budgets, the acceptance tier and the fit bounds. There are **no
   application-specific MAP templates for the stage plan**; the `applications` field pins an analysis template that
   runs only at S6. §11.4.

3. **RUN is a fixed stage pipeline with a bounded round loop inside each fit stage, and human signature gates —
   not an agent loop, not a workflow graph.** `CAMPAIGN_STAGES = ("S0","S1","S2","S3","SM","SJ","S4","S5","S6","S7")`
   is iterated with a plain `for` (`services/orchestrator/src/modeler_orchestrator/local_runner.py:479`). There is no
   transition table, no dependency graph, no parallelism across stages, no conditional edges. §12.

4. **The one adaptive decision in the loop is a choice from a deterministic, ruleset-fixed list — the LLM does not
   make that choice, and three of the five things it can choose do nothing.** `diagnose_round` maps a round's PK residuals and
   optimiser signals to permitted actions through `rulesets/diag_rules.yaml` (v0.7, UNVERIFIED, 20 rules); the
   strategist "may not add actions outside this set". The production call passes **no `decider`**
   (`campaign_activities.py:1149-1152`), so `strategist.decide` short-circuits to *the first not-yet-tried permitted
   action*. `llm_decider` has no production caller. **The calibration loop is deterministic today.** And of the five action
   verbs the ruleset can return, only `fit` and `fix_and_refit` are executed: `branch`, `switch` and
   `switch_algorithm` re-simulate the unchanged model while counting as an action tried, so **MS-01's only structural
   comparison cannot happen**. §12.5, §13.4, §25.2 B14.

5. **Models the product produces can be reopened in native PK-Sim, with real evidence — and MoBi is not
   integrated at all.** The S7 package converts each bundled snapshot to a `.pksim5` project *using PK-Sim itself*
   (`run_job.R:204-205`), and `golden/golden_roundtrip.R:53-77` proves snapshot → `.pksim5` → snapshot with a
   content comparison that fails on anything lost. `golden/reference_compare.R` compares published OSP simulations
   against the pipeline's regenerated ones at 1e-6 of peak across 13 models. **Caveat:** in-campaign `.pksim5`
   generation has *not yet been run on the server*, and no round-trip result file is committed — the per-pair numbers
   survive only as `CHANGELOG.md` prose. **MoBi: NOT FOUND in code**, DOCUMENTED ONLY as the planned P2 route for
   PK/PD (APP-17, F-306) and biologics TMDD (F-308). §6.5, §6.6.

6. **The scientific vocabulary is harvested from the engine, never invented — and this is enforced.** PK-Sim
   parameter paths, process parameter tables, units, kidney parameters and expression profiles all carry a dated
   harvest provenance (e.g. `pksim_paths.py:1-26`, "harvested … on the Linux engine, ospsuite 12.4.4, adt-server,
   2026-09-18"), and the code raises rather than guesses. Two historical defects that silently produced wrong models
   — a raw `ValueOrigin` label making PK-Sim drop a simulation, and an unbound process parameter leaving a model with
   no clearance — are each guarded in depth, with the defect written into the comment beside the guard and a
   regression test. §6.4, §15.4.

7. **Every scientific threshold in the product is UNVERIFIED.** All five rulesets, the parameter registry, the slot
   catalogue, the requirement templates and MS-01 itself carry `status: UNVERIFIED` or an equivalent marking: the
   owner has approved them, **no PBPK SME has signed any of them**. That includes the acceptance limits, the
   diagnostic thresholds, the evidence-signal thresholds, the f2 conditions and the DDI cut-offs. §15.2.

8. **Governance is unusually well built at the record layer and incomplete at the qualification layer.** Two
   independent hash-chained append-only audit trails, write-once artifact versions, signatures bound to a record's
   SHA-256 with step-up re-authentication, computed (never stored) staleness, a reproducibility gate that re-runs
   every bundled snapshot on a fresh engine and compares at 1e-6, and a real-data rule that refuses to sign a verdict
   resting on synthetic data. But engine qualification **stops at `BUILT`**: nothing ever writes an `engine_images`
   row, nothing sets `QUALIFIED`, there is no QA e-signature and no context-of-use scoping, and the database schema
   cannot hold most of the record. §15.

9. **The product has never completed one project end to end through its own user interface.** The tracker's own
   words: *"One project end to end in the web app, as a user: upload → Data room → Send → Inputs → MAP signed →
   PK-Sim snapshots → campaign runs on real PK-Sim → results shown. **It has never been done once from the user's
   side.**"* (`docs/plans/TRACKER.md`, Current focus). The furthest recorded run (2026-12-09, the server's own
   PK-Sim) reached a signed MAP and escalated at S2; the most recent walkthrough (2026-12-11) was **blocked at the
   send** by a salt-molecular-weight defect and never reached the engine. §24.

10. **Scale and shape.** ~283 000 lines of tracked first-party source across 8 Python packages, 21 R scripts and a
    Next.js web app; **3 510** Python test functions plus 91 Playwright end-to-end specs; a 203-operation OpenAPI contract
    pinned by a snapshot test; eight enforced architectural layers with **zero** recorded boundary exceptions; **80**
    hash-locked files. §4.

### 1.3 What a next-generation MAP/RUN layer can build on, and what it must add

| Can be reused essentially unchanged | Must be extended | Does not exist |
|---|---|---|
| The CPF as the single system of record, with every simulation regenerated from it (so a fitted value propagates by construction) | `STAGE_PLAN` → a per-application, per-question activity plan | Any hypothesis object: competing explanations, discriminating experiments, hypothesis status |
| The engine port (`EngineRun = Callable[[EngineJob], EngineManifest]`), job contract, hash verification and manifest | The MAP schema → prerequisites, parallelism, conditionals, amendment-from-results | Any activity graph, dependency resolution or parallel scientific activities |
| The PI spec builder and the `run_pi.R` layer (log scale, relative groups, Hessian CI, correlations, multi-study simultaneous fitting) | The diagnostics ruleset → mechanism-level reasoning (the mechanism catalogue is an empty shell today) | Backtracking, rollback, checkpoint-and-branch |
| Acceptance, evaluation, VPC, sensitivity, uncertainty, NCA, metrics, virtual BE | The strategist seam → a genuine reasoning loop, with its proposals audited (today they are not logged at all) | Application-aware workflow generation; 17 of 19 applications are `not_supported` in code |
| The whole governance spine: artifacts, audit chains, signatures, staleness, reproducibility bundle, locked files, layer boundaries | Qualification: `engine_images`, `QUALIFIED`, CoU scoping, QA signature | Profile-likelihood / bootstrap confidence intervals; identifiability inside the loop is built but unwired |

---

## 2. Product vision and current scientific scope

### 2.1 Identity and positioning

| Attribute | Value | Evidence |
|---|---|---|
| Name | Modeler One | `README.md:1` |
| Version | `0.1.0`; no release, no tag | root `pyproject.toml:5`; `docs/api/openapi.json` `info.version` |
| Stated purpose | "An enterprise web platform that automates PBPK modeling and simulation on the open-source Open Systems Pharmacology Suite (PK-Sim, MoBi), from question of interest to a signed ICH M15 assessment table and a reviewer-reproducible submission package." | `README.md:3-5` |
| Engine commitment | OSP Suite only; "No Simcyp or GastroPlus" (assumption A2) | `docs/ARCHITECTURE_PACK.md:19` |
| Regulatory frame | ICH M15 (Step 4, adopted 29 Jan 2026) as the common framework for FDA, EMA and PMDA, with regional PBPK reporting guidance on top (assumption A1) | `docs/ARCHITECTURE_PACK.md:17` |
| Governing standard | MS-01, a committed and locked operating procedure the platform executes | `docs/PBPK_MODELING_WORKFLOW.md`; `docs/architecture/locked-files.json` |
| Owner model | A single product owner who is also the sole SME gate; rulesets, acceptance criteria and MS-01 change only with that person's explicit approval and stay `UNVERIFIED` | `CLAUDE.md`, "Scientific ground rules"; every ruleset header |

**The two stated goals**, from the project's own working rules (`CLAUDE.md:3-5`):
a **regulator-reviewable model package** (ICH M15, 21 CFR Part 11), and **simulations and parameter identification
finishing within an hour** on the owner's servers.

### 2.2 Target users and roles — IMPLEMENTED (five realm roles)

Five Keycloak realm roles exist (`deploy/keycloak/realm-modeler.json`; `services/api/src/modeler_api/auth.py`):
`modeler-viewer`, `modeler-curator`, `modeler-reviewer`, `modeler-qa`, `modeler-admin`. The product also names
functional roles in the flow rather than in the role model: a **MIDD lead** signs the MAP, a **scientific reviewer**
signs the evaluation, **QA** releases. Project-level membership is separate from realm roles and carries a
single-owner rule (`packages/project-model/src/modeler_project/members.py`), audited on every change.

Three deployment profiles are declared as a setting, `tenancy_mode: "saas-pooled" | "cro-silo" | "onprem-single"`
(`services/api/src/modeler_api/config.py:17`), matching assumption A4. Only the single-node profile is exercised;
see §3.7.

### 2.3 Scientific methodology actually supported

**Whole-body PBPK for small molecules, built from PK-Sim's template, calibrated against clinical plasma
concentration–time data.** Concretely, from code:

| Element | Supported today | Evidence |
|---|---|---|
| Routes | IV bolus, IV infusion, oral | `Route` enum, `campaign/split.py:54-59`; `BUILDER_ROUTES` in `feasibility.py`. Subcutaneous, intramuscular, dermal, inhalation are declarable in the brief (`brief.py:ROUTES`) but **not buildable** |
| Formulations | solution, suspension, immediate-release tablet/capsule (Weibull release), particle dissolution, particle bins | `FormulationKind` (`split.py:66-72`); `cpf/formulations.py` `SUPPORTED_TYPES`. **Lint80 and table release are not placed** |
| Dosing | single dose; multiple dose at a fixed interval; phased regimens (loading then maintenance); per-kg doses | `StudyRecord.dose_phases`, `dosing_interval_h`, `n_doses`, `dose_per_kg` (`split.py:183-240`) |
| Elimination | hepatic metabolism (first-order CLspec, Michaelis-Menten Km/Vmax, kcat), total hepatic plasma clearance, renal glomerular filtration (GFR fraction), renal tubular secretion, active transport (transporter kcat/Km/Vmax), enterohepatic recycling fraction | `reference/osp_import.PROCESS_PARAMETERS` (18 harvested process types); registry families `elim.`, `transp.` |
| Distribution | PK-Sim partition-coefficient and permeability calculation methods, selectable as *branches* (compared, never fitted); lipophilicity, fu, B:P | `STAGE_PLAN["S1"]["branches"] = ("dist.partition_method", "dist.permeability_method")` (`map.py:54`) |
| Populations | PK-Sim virtual populations from study demographics (population, sex, age range, weight, height, share of women), 100 individuals for the VPC gate, seeded occasions for virtual BE | `run_job.R:215-285`; `campaign/vpc.py` |
| Multi-compound | parent + metabolites + enantiomers as a **model system**, each analyte judged on its own, metabolites fitted at a dedicated stage SM | `pbpk_domain/system.py`; MS-01 v1.3 (UNVERIFIED) |
| Pharmacodynamics | **NOT SUPPORTED, and refused at the feasibility gate** | `feasibility.py:224-226` |
| Biologics / large molecules | **NOT SUPPORTED** — "the builder makes small-molecule models only" | `plan.py:315` |

### 2.4 Modelling applications: 19 declared, 2 run, 17 refused

The product carries an explicit, machine-readable statement of what the campaign does with each declared
application — **`APPLICATION_SUPPORT`** in `packages/project-model/src/modeler_project/plan.py:296-318`. This is
unusually honest and is the single most useful artifact for scoping a next-generation layer. Verbatim:

| Code | Application | Support | Code's own reason |
|---|---|---|---|
| APP-01 | model build and verification | `campaign` | "S0–S5 build, fit and validate the model; S7 reports it" |
| APP-11 | absorption and formulation | `campaign` | "S2 and S3 fit absorption and the formulations" |
| APP-14 | virtual bioequivalence | `runs` | "S6 runs the `vbe-crossover` template once its inputs are given" |
| APP-12 | food effect | `partial` | "fed studies are judged at S5 as their own group; the S3 fed fit has no engine path yet" |
| APP-02 | FIH translation | `not_supported` | "no stage translates preclinical data to a first-in-human dose" |
| APP-03 | enzyme DDI | `not_supported` | "S6 runs no DDI template yet (`ddi-cyp3a4-victim` is a draft no stage runs)" |
| APP-04 | transporter DDI | `not_supported` | "S6 runs no transporter DDI template yet" |
| APP-05 | pharmacogenomics | `not_supported` | "S6 simulates no genotype other than the studies' own" |
| APP-06 | pediatric extrapolation | `not_supported` | "S6 simulates no population other than the studies' own" |
| APP-07 | hepatic impairment | `not_supported` | same |
| APP-08 | renal impairment | `not_supported` | same |
| APP-09 | pregnancy and lactation | `not_supported` | same |
| APP-10 | geriatrics, obesity, ethnicity | `not_supported` | same |
| APP-13 | pH-dependent DDI | `not_supported` | "S6 runs no pH-dependent DDI template yet" |
| APP-15 | tissue exposure | `not_supported` | "S6 reports plasma AUC and Cmax only" |
| APP-16 | large molecules | `not_supported` | "the builder makes small-molecule models only" |
| APP-17 | PK/PD | `not_supported` | "the campaign has no PD model" |
| APP-18 | dose and regimen | `not_supported` | "S6 does not simulate the brief's prediction regimens yet" |
| APP-19 | chemical risk | `not_supported` | "no chemical risk template exists" |

`_RUNNABLE_TEMPLATES = {"APP-14": "vbe-crossover"}` (`plan.py:286`) is the complete set of analysis templates any
stage executes. An application marked `partial` or `not_supported` becomes **a warning acknowledged into the MAP's
limitations at signing** (owner decision, 2026-10-19) rather than a silent omission.

### 2.5 Development stage

**Pre-first-project.** The platform builds, tests (3 510 Python test functions, 91 browser specs) and deploys to one server,
and S0–S5 have each been passed by a campaign on real PK-Sim using known-truth synthetic data. What has not happened
is a complete project driven by a user: see §24 and the tracker's own statement quoted in §1.2 item 9. Two active
workstreams dominate the tracker: *reproducible, complete reading of a client delivery* (tasks T73–T90) and the
*fitting strategist* (FS-10 … FS-27, design approved 2026-12-11), which is explicitly a rebuild of the calibration
decision layer this document describes in §12.

### 2.6 Architectural decisions and their recorded rationale

The decision register is maintained as prose across `docs/CONTINUATION_PACKAGE.md` §1, `docs/plans/TRACKER.md` and
each plan file. Decisions load-bearing for MAP/RUN:

| id | Decision | Where it shows in code |
|---|---|---|
| D-04 | Stage SJ (joint refinement) exists; every study weighs equally in it; budget split S1 20 % / S2 20 % / S3 7 % / SJ 15 % | `BUDGET_FRACTION` (`map.py:85-88`); `build_fit_spec(equal_study_weights=...)` |
| D-05 / D-06 | §6.6 runs as an external-validation feedback cycle inside the campaign, with a "new evidence" path; one learn cycle per class | `feedback.py`, `LEARN_CAP_PER_CLASS` |
| D-14 | A signed deviation after signature creates a **new MAP version** superseding the signed one | `MapDocument.revise`, `supersedes_sha256` |
| D-15 | External study values are blinded until the MAP is signed; the reveal is audited | `modeler_project/blinding.py` |
| D-19 | Only real observed data can sign off a model; synthetic/illustrative data yields "TEST ONLY" verdicts | `pbpk_domain/data_origin.py` |
| D-25 | Multi-compound phase 2: model systems, stage SM | `pbpk_domain/system.py`, `METABOLITE_STAGE` |
| D-26 | The VBE template's variability and trial size are never defaulted — the person gives them | `TemplateInput.never_default` validator |
| D-27 | Values flow in without a per-item decision; a person excludes what is wrong | `evidence_register.propose` |
| D-32 | Source-selection rule: within 10 % keep one value with all sources; within 2-fold the best source; beyond it a person chooses; never averaged | `modeler_project/source_selection.yaml` |
| D-35 | A campaign is judged by the criteria that were **signed**, not by the ruleset file at run time | `MapAcceptance.as_ruleset()` (`map.py:~278`) |
| D-36 | A start refuses a CPF that departs from its signed MAP | `cpf_differences` (`map.py:~465`), `_map_departures` (`campaign_activities.py:135`) |
| D-37 | Every MS-01 fit candidate a person neither estimates nor holds fixed is fitted when the diagnosis names it | `_fittable_candidates` (`campaign_activities.py:886`) |
| D9 / D10 | Compose-first deployment; standalone federation-ready Keycloak | `docker-compose.yml`, `deploy/keycloak/` |
| D11 | The engine plane holds no credentials — presigned URLs per job | **PARTIALLY IMPLEMENTED**: `objectstore.py` built, worker hard-codes `LocalObjectStore()` (`worker.py:30`) |

---

## 3. Current architecture

### 3.1 Shape in one paragraph

A Python monorepo of eight workspace packages arranged in **eight enforced layers**, a FastAPI HTTP service, a Next.js
web application that calls it through one generated typed client, and a **PK-Sim engine reached as a hash-verified
subprocess behind an entry-point port** — never imported, never linked (a GPLv2 boundary the code states explicitly,
`services/engine-worker/src/modeler_engine/runner.py:5`). Campaigns execute in-process on a daemon thread in the
single-node runner; a complete Temporal implementation exists but is not the deployed path.

### 3.2 System architecture (actual, not aspirational)

```mermaid
graph TB
  subgraph L7["L7 · apps/web — Next.js app router"]
    WEB["38 pages · 274 TS/TSX modules<br/>3 product screens: Data room → MAP → Run"]
    APIC["lib/api.ts — the ONLY module that may fetch<br/>lib/api-types.ts generated from openapi.json"]
    WEB --> APIC
  end

  subgraph L6["L6 · modeler_api — FastAPI (HTTP only)"]
    RT["~30 routers · 184 paths / 203 operations<br/>project · dataroom · brief · evidence · client-data<br/>inputs · plan · campaign · escalations · signatures<br/>slots · read · write · results · admin · system"]
    AUTH["auth.py (locked) — JWKS/Keycloak or DevVerifier<br/>compliance/signatures.py (locked) — 21 CFR 11.50/11.70/11.200"]
    SEAM1["execution.py — the ONLY module that may import the orchestrator"]
    SEAM2["agent_jobs.py — the ONLY module that may import the agents"]
    RT --> AUTH
    RT --> SEAM1
    RT --> SEAM2
  end

  subgraph L5["L5 · orchestrator + engine worker"]
    LOCAL["local_runner.LocalExecutor (1507 lines)<br/>THE DEPLOYED PATH — daemon thread, in-process"]
    TEMP["campaign.py + workflows.py + worker.py<br/>Temporal: built, NOT deployed; SJ/S6/S7 hard-SKIPped"]
    ACTS["campaign_activities.py (1191 lines)<br/>plan_campaign · plan_stage · build_round_snapshot<br/>prepare_round_job · run_round · evaluate_round<br/>diagnose_round · choose_action · VPC jobs"]
    ENG["modeler_engine.runner.EngineRunner<br/>subprocess · env allow-list · sha256 in and out"]
    LOCAL --> ACTS
    TEMP -.-> ACTS
    ACTS --> ENG
  end

  subgraph L4["L4 · modeler_agents — the LLM edge"]
    AG["22 agents · llm.run_tool_loop<br/>output ONLY via a submit_* tool whose handler<br/>runs deterministic checks and returns problems"]
    STRAT["strategist.py — chooses among PERMITTED actions only<br/>LLM path built, NOT wired in production"]
  end

  subgraph L3["L3 · modeler_project — artifacts P0–P6"]
    WS["Workspace · write-once versions · computed staleness<br/>approvals bound to a content hash · hash-chained audit"]
    OWN["one writer per artifact kind<br/>map_artifact owns MAP/main"]
    WS --> OWN
  end

  subgraph L2["L2 · intake + storage"]
    INT["modeler_intake — deterministic file reading,<br/>MappingSpec v2, recipes; may NOT call an LLM"]
    STO["modeler_storage — Postgres audit chain,<br/>Part 11 store, read models, job leases"]
  end

  L1["L1 · modeler_contracts — EngineJob/EngineManifest/RunRequest<br/>CampaignRequest/RoundContext/FitRoundRequest · ports · runtime env"]
  L0["L0 · pbpk_domain — ALL science<br/>CPF · snapshot builder · MS-01 stages · MAP generator<br/>acceptance · diagnostics · fitting · NCA · VBE · M15 · reproducibility<br/>5 rulesets + parameter registry (all UNVERIFIED, all locked)"]

  PKSIM[("PK-Sim via ospsuite 12.4.4<br/>R 4.6.1 · .NET 8 · Linux only<br/>Rscript run_job.R / run_pi.R")]
  PG[("PostgreSQL 16<br/>4 migrations · audit · signatures<br/>campaigns · agents")]
  FS[("Read root — per tenant<br/>artifacts/ approvals.jsonl blobs/<br/>audit.jsonl intake/ dataroom/ memo/")]
  KC[("Keycloak 26<br/>OIDC + step-up (acr)")]
  LLM[("LLM providers<br/>Anthropic API · Bedrock<br/>OpenAI-compatible (LiteLLM/Groq/NVIDIA)")]
  PUB[("Public sources<br/>PubChem · openFDA · ChEMBL<br/>Europe PMC · Ollama web search")]

  APIC ==>|HTTPS, typed| RT
  SEAM1 --> LOCAL
  SEAM2 --> AG
  AG --> STRAT
  RT --> WS
  WS --> FS
  RT --> STO
  STO --> PG
  AUTH --> KC
  ACTS --> L0
  WS --> L0
  AG --> LLM
  AG --> PUB
  ENG ==>|"job.json + inputs/ → outputs/ + manifest"| PKSIM
  L0 -.->|"imports nothing first-party"| L0
```

**Layer rule, verbatim from the enforcement file** (`tests/architecture/boundaries.toml`): "A package imports only
itself or a lower layer; two packages on one layer do not import each other." The exceptions list is **empty** —
`[[allow]]` has no entries, and the comment records the history: "2026-10-07: 48; removed: 13 by phase 3b, 10 by 5a,
14 by 5b, 3 by 5c, 4 by 5d, the last 4 by 8c. None is left."

### 3.3 Component responsibilities, inputs, outputs, dependencies

| Layer | Package | Responsibility | Key inputs | Key outputs | May not |
|---|---|---|---|---|---|
| L0 | `pbpk_domain` | All science: CPF, snapshot builder, MS-01 stages, MAP generation, acceptance, diagnostics, fitting specs, NCA, metrics, VBE, dissolution, M15, reproducibility, reports, rulesets | CPF, study records, split, MAP, engine results | Snapshots, MAP documents, verdicts, diagnoses, fit specs, MAR, bundle manifests | import anything first-party |
| L1 | `modeler_contracts` | Typed DTOs crossing process boundaries, the engine port, the `MODELER_*` runtime reader | — | `EngineJob`, `EngineManifest`, `CampaignRequest`, `RoundContext`, `FitRoundRequest`, `RunRequest` | hold logic |
| L2 | `modeler_intake` | Deterministic file reading (XLSX, CSV, PDF, DOCX, SAS XPT, OCR), `MappingSpec` v2, recipes, citation checking | Client files | Parsed tables, cited values, recipes | call an LLM |
| L2 | `modeler_storage` | Postgres audit chain, Part 11 store, campaign read model, repositories, job leases | — | Persisted records | import the API or orchestrator |
| L3 | `modeler_project` | Pipeline artifacts P0–P6: versions, staleness, impact, approvals, audit, brief, requirements, evidence, datasets, client data, inputs/CPF assembly, plan, MAP artifact, Data room | Documents, evidence, decisions | Immutable artifact versions, the signed MAP artifact, the assembled CPF | know about HTTP |
| L4 | `modeler_agents` | The LLM edge only — agents propose; code and people decide | Stored documents, tables, context | Proposals with quotes, candidate values, action choices | hold deterministic rules others need |
| L5 | `modeler_orchestrator` | Campaign execution: stage sequence, round loop, budgets, escalation, resume, packaging | `CampaignRequest`, CPF, MAP, observed data | Stage outcomes, monitor artifacts, the S7 package | import `modeler_api` |
| L5 | `modeler_engine` | Engine worker: subprocess invocation, hash verification, manifest | `EngineJob` | `EngineManifest` + output files | — |
| L6 | `modeler_api` | HTTP only: auth dependencies, request → service, typed response | HTTP | JSON | hold business logic; routers import routers |
| L7 | `apps/web` | Pages, one generated API client, typed hooks | HTTP | UI | hand-write API types |

### 3.4 API architecture — IMPLEMENTED, contract-pinned

OpenAPI 3.1.0, **184 paths / 203 operations / 682 schemas** (`docs/api/openapi.json`). 142 paths sit under
`/api/v1/projects`, so the project is the dominant aggregate. By tag: `client-data` 41, `admin` 29, `dataroom` 25,
`plan` 19, `brief` 18, `evidence` 16, `read` 11, `project-pipeline` 10, `inputs` 6, `write` 5, `escalations` 4,
`members` 3, `requirements` 3, `slots` 3, `signatures` 2, `projects` 2, `campaigns` 1, `results` 1.

Two guardrails make this contract load-bearing rather than documentary:
`tests/architecture/test_openapi_contract.py` fails when the live routers' document differs from the committed
snapshot, listing added/removed/changed operations and schemas; and `apps/web/lib/api-types.ts` is generated from
that snapshot and checked by `npm run typecheck`. `test_response_models.py` additionally requires **every** route of
**every** router to answer with a pydantic model — the `untyped` and `open` allow-lists in `boundaries.toml` are both
empty, and "a new entry needs the owner's approval".

### 3.5 Persistence — a file-first read root plus PostgreSQL for Part 11

There is no ORM-centred data model. The authoritative store is a **per-tenant file tree** with write-once semantics
(`packages/project-model/src/modeler_project/store.py:3-13`):

```
<read_root>/<tenant>/
  projects/<project_id>/
    artifacts/<kind>/<id>/v0001.json      immutable, zero-padded, linked into place; rewrite raises
    approvals.jsonl                       append-only under flock
    blobs/<sha256>                         content-addressed, write-once
    intake/{files,runs,mappings,review}.jsonl + ledger/   chained logs with torn-tail repair
    dataroom/…                             the Data room's own store
  audit.jsonl                              the tenant's hash chain
  memo/                                    memoised engine runs
  agent_runs/<run_id>/{run.json,steps.jsonl}
```

**Artifacts are addressed by `(tenant, project, kind, artifact_id, version)`, not by URI and not by hash** — the
sha256 is an integrity field. Version numbers are consecutive integers from 1, assigned as `latest.version + 1`
(`workspace.py:139`); lineage is explicit via `derived_from: tuple[ArtifactRef, ...]`; commit is idempotent for
identical content *and* identical lineage; any later version requires a non-blank reason.

PostgreSQL carries four migrations (`services/api/migrations/0001_core.sql` … `0004_part11_records.sql`): core
(including an `engine_images` table), campaigns, agents, Part 11 records. In production the Part 11 store **must** be
Postgres and that database must answer before the API serves anything (`config.check_part11`).

Engine artifacts are addressed by URI + sha256 inside `EngineJob`/`EngineManifest`; the orchestrator writes
snapshots and specs to the campaign directory and passes `file://` URIs. An S3/MinIO object store exists
(`modeler_storage.objects`, `modeler_engine/objectstore.py`) but the worker hard-codes the local store.

### 3.6 Authentication, authorization, tenancy — IMPLEMENTED with a documented dev bypass

- **Authentication**: OIDC against Keycloak via JWKS (`auth.JwksTokenVerifier`), or `DevVerifier` — "DEV ONLY:
  accepts any bearer token and returns a fixed development principal (all roles, all projects)" (`auth.py:90-96`,
  a locked file). **A production deployment refuses to start with `MODELER_DEV_AUTH` set** (`config.check_auth`);
  pilot deployments may run it.
- **Authorization**: realm roles plus per-project membership; `memberships.admit` is "the only place a principal's
  projects are widened" and is called only by `auth.current_principal`.
- **Signatures**: `compliance/signatures.py` (locked) implements 21 CFR 11.50 (printed name, UTC timestamp, meaning),
  11.70 (bound to the record's SHA-256) and 11.200 (both identification components re-verified at every signing),
  with meanings `Authored | Reviewed | Approved | QA Released`.
- **Tenancy**: a `tenancy_mode` setting and a per-tenant read root; every artifact path, audit chain and job lease is
  tenant-scoped. Only `onprem-single` is exercised.

### 3.7 Deployment — one server, no Kubernetes in the repository

`docker-compose.yml` is explicitly **local development only** ("Not a deployment profile: production runs on
Kubernetes via Helm") and brings up `postgres:16`, `minio`, `temporalio/temporal`, `keycloak:26.0`, the API and an
optional `engine-worker` profile with `network_mode: bridge` and the note "production engine pods run with egress
denied by network policy".

**`[DOC≠CODE]` There is no Helm chart, no Kubernetes manifest and no Terraform anywhere in the repository**
(`git ls-files` finds none), although `docs/ENGINEERING_PLAN.md` and T-29 describe a Helm umbrella and a k3s runbook.
The real deployment is a single Ubuntu server reached over SSH: `bash deploy/dev/deploy_to_server.sh` rsyncs the
checkout, installs dependencies, builds the web app and restarts; `deploy/server/` holds the lifecycle scripts
(`run_modeler.sh`, `postgres.sh`, `keycloak.sh`, `qualify.sh`, `status_modeler.sh`, `stop_modeler.sh`,
`install_autostart.sh`) and `_env.sh`, which sets `MODELER_DEPLOYMENT=production`. The server runs PK-Sim from its
**own installation**, not the published image, and records its harvested catalogue's digest as
`catalog:sha256:<hex>` in place of an image digest.

CI (`.github/workflows/ci.yml`) runs: ruff lint; pytest with a requirement trace matrix, a JUnit report and a
generated validation pack; web typecheck and production build; Playwright browser flows **on the stub engine**; API
image build and `/health` smoke; gitleaks secret scan; Trivy filesystem scan. Two further workflows —
`engine-image.yml` (the golden qualification gate, SBOM, cosign, push by digest) and `reference-models.yml` (23
round-trip tasks across 13 OSP models) — are manual.

### 3.8 Execution, queues and workers

`MODELER_EXECUTION_BACKEND` selects `local` (default, and what `deploy/server/_env.sh` sets) or `temporal`.
In `local` mode `start_campaign` runs `LocalExecutor` on a daemon thread in the API process; concurrency control is
file-based (`flock` leases in `modeler_storage.jobs`, an exclusive lock for store ownership, and
`interrupt_orphaned_campaigns` to mark campaigns a crash abandoned). Engine jobs inside a round — fit starts and VPC
populations — run concurrently in a `ThreadPoolExecutor`, each as its own engine subprocess, sized by
`fit_workers(...)`. Agent jobs run as background tasks with leases and per-run budgets.

### 3.9 Error handling, logging, monitoring

Engine failures surface rather than hang: the stage catch-all in `LocalExecutor.run` converts any exception into a
`FAILED` stage outcome with the exception text as a finding, with the comment "Without this the background thread
dies silently and the campaign sits at RUNNING forever". The engine contract carries `PROGRESS`/`WARNING` on stdout
and a 4 KB stderr tail; Temporal maps the three engine error classes to **non-retryable** application errors.
A per-project "doctor" (`services/api/src/modeler_api/doctor.py`) and a System status view read the server's logs and
engine identity. Campaign state is written continuously as monitor artifacts by `CampaignArtifactWriter`, including a
change ledger of every parameter change and the verdicts it moved.

**One asymmetry worth noting for a next-generation layer:** on a non-zero engine exit the runner raises *before*
uploading outputs, so diagnostic output from a failed run is discarded; only a cancellation preserves partials under
`<outputs_uri>/cancelled`.

---

## 4. Repository and implementation map

### 4.1 Scale

| Measure | Value |
|---|---|
| Tracked first-party source | 836 `.py`, 609 `.ts`/`.tsx`, 21 `.R` |
| Tracked files by top directory | `docs/` 1 166 · `packages/` 521 · `apps/` 429 · `validation/` 425 · `services/` 344 · `design-review/` 332 · `deploy/` 41 · `tests/` 26 · `.github/` 3 |
| Lines (tracked `.py`/`.ts`/`.tsx`/`.R`) | `apps/web` 79 463 · `project-model` 78 128 · `api` 41 437 · `agents` 24 028 · `pbpk-domain` 22 526 · `data-intake` 22 201 · `orchestrator` 9 349 · `engine-worker` 2 947 · `storage` 2 509 · `tests/` 2 477 · `run-contracts` 714 — **≈ 283 800** |
| Python tests (`def test_*`) | **3 510 across 348 files** (packages 2 156 · services 1 233 · `tests/` 121); `packages/pbpk-domain` alone was run during this inspection: **874 passed, 1 skipped in 6.55 s** |
| Browser tests | 91 Playwright specs under `apps/web/e2e/` (run in CI against the **stub** engine) |
| Locked files | 80 files across 35 patterns, hash-verified; re-hashed during this inspection: 0 changed, 0 added, 0 removed |
| API contract | 184 paths / 203 operations / 682 schemas; the committed snapshot was rebuilt during this inspection and is byte-identical to the running app's |
| Architecture guardrails | 14 test modules in `tests/architecture/`; 0 import-boundary violations, 0 recorded exceptions |
| `CHANGELOG.md` | ≈ 340 000 tokens — searched with `grep`, never read whole, per the project's own rule |

### 4.2 Directory map

```
Modeler_One_AI/
├─ packages/                       ← L0–L3 libraries (uv workspace members)
│  ├─ pbpk-domain/      (L0) src/pbpk_domain/ — ALL science. 40 modules + 7 data packages.
│  │   cpf/ (models, build, binding, completeness, formulations, process_bindings)
│  │   campaign/ (map, round_build, evaluate, split, evidence, identifiability, prediction, vpc)
│  │   snapshot/ (builder 1302 l, models, parameter_transfer, validation)
│  │   reference/ (osp_import 2084 l, roundtrip, refit, exclusions)
│  │   report/ (mar, campaign_mar, validation_pack, render)
│  │   rulesets/ (5 YAML, all UNVERIFIED, all locked) · parameters/registry.yaml (locked)
│  │   slots/ (catalog.yaml, metadata.yaml — both locked) · mechanisms/ (schema only, 0 entries)
│  │   requirements/ (6 locked templates) · requirement_drafts/ (15, inert) · reading_checklists/ (17)
│  │   analysis_templates/ (2 locked DRAFT: vbe-crossover, ddi-cyp3a4-victim)
│  │   acceptance · diagnostics · fitting · fit_spec · identifiability · nca · metrics
│  │   bioequivalence · vbe · dissolution · ddi_static · kidney · expression · digitize
│  │   system · units · spread · catalog · data_origin · m15 · reproducibility · atomic_io
│  ├─ run-contracts/    (L1) src/modeler_contracts/ — runs.py (387 l), ports.py, runtime.py
│  ├─ data-intake/      (L2) src/modeler_intake/ — file readers, mapping_spec.py, recipes, OCR, vault
│  ├─ storage/          (L2) src/modeler_storage/ — Postgres audit, Part 11 store, read models, jobs
│  └─ project-model/    (L3) src/modeler_project/ — 116 modules, 47 341 lines
│      artifacts · store · workspace · audit · members · archive · documents · diff
│      brief · brief_ops · requirements · data_plan · feasibility · identity · steps
│      evidence · evidence_register · dataset_register · client_data · dissolution_register
│      inputs (CPF assembly) · plan (1178 l) · map_artifact · review · blinding · estimation
│      dataroom/ (34 modules, 16 403 lines) · intake_store · mapping_cache · delivery_map
│      8 YAML rulesets (source_selection, evidence_grading, fit_bounds, intake_rules,
│      m15_draft, client_reconciliation, dataroom_rules, dataroom_layers) — NOT locked
├─ services/
│  ├─ api/             (L6) src/modeler_api/ — ~30 routers + auth, signatures, part11, db, views
│  │                   migrations/0001_core.sql … 0004_part11_records.sql
│  ├─ orchestrator/    (L5) src/modeler_orchestrator/ — local_runner 1507 l, campaign_activities 1191 l,
│  │                   campaign, package_activities, fitting_activities, feedback, joint, memo,
│  │                   vbe_activities, identifiability_activities (unwired), workflows, worker
│  ├─ engine-worker/   (L5) src/modeler_engine/ — runner, worker, objectstore, registration
│  │                   r/ — run_job.R (384 l), run_pi.R (432 l), harvest_catalog.R, benchmark.R
│  │                   golden/ — the qualification gate + 16 OSP fixtures + catalog.json  (LOCKED)
│  │                   Dockerfile — R 4.6.1 + ospsuite 12.4.4 + PI 2.2.0 + rSharp 1.2.2 + .NET 8 (LOCKED)
│  └─ agents/          (L4) src/modeler_agents/ — 22 agents, llm.py, claude.py, strategist.py,
│                      dataroom/, slots/, evals/, spend.py, web_search.py, structured_sources.py
├─ apps/web/           (L7) Next.js 16 app router — 38 pages, 274 TS modules, 91 e2e specs
│                      lib/api.ts (the only fetcher) · lib/api-types.ts (generated, 24 582 l)
├─ tests/architecture/ 14 guardrail tests + boundaries.toml (LOCKED)
├─ tests/validation/   benchmark-case validators
├─ validation/         5 synthetic client deliveries + generators + checker + walkthroughs + RUNS.md
├─ deploy/             dev (fixtures, docker engine, deploy script) · server (lifecycle, qualify)
│                      keycloak (realm + theme) · proof (T-56 kit) · reference (OSP round-trip driver)
├─ docs/               1 166 files; canonical: PBPK_MODELING_WORKFLOW (MS-01, LOCKED),
│                      CONTINUATION_PACKAGE, ARCHITECTURE_PACK, ARCHITECTURE_BOUNDARIES,
│                      ENGINEERING_PLAN, SME_SIGNOFF, P5_PLAN_CANVAS, USING_THE_TOOL
│                      api/openapi.json · architecture/locked-files.json · architecture/parameter-vocabulary.json
│                      plans/ (70+, incl. TRACKER.md, FS_TRACKER.md) · tasks/ (114)
├─ reports/            CI evidence: validation-pack.md, trace-matrix, junit.xml (2026-09-19),   [GITIGNORED: not in the repository]
│                      case-studies/ (12 JSON — engine declared "analytical stand-in (NOT PK-Sim)")
├─ design-review/      332 files — an archived UI exploration, not product code
└─ CLAUDE.md · CHANGELOG.md · Makefile · docker-compose.yml · pyproject.toml (uv workspace)
```

### 4.3 Languages, frameworks, tooling

Python 3.12 (pydantic v2 frozen models, FastAPI, uv workspace, ruff at line length 130, pytest with a `req` marker
for the requirement trace matrix); R 4.6.1 for every engine script (`ospsuite`, `ospsuite.parameteridentification`,
`jsonlite`, `digest`, `DEoptim`, `nloptr`, `numDeriv`); TypeScript / Next.js 16 / React with TanStack Query and
`plotly.js-dist-min`; PostgreSQL 16; Keycloak 26; Temporal (built, not deployed); Docker for the engine image.

**`[DOC≠CODE]`** `docs/ARCHITECTURE_PACK.md` §5.9 specifies Next.js 15 with Zustand, AG Grid and Ketcher. The app is
Next 16 and `apps/web/package.json` contains none of those three libraries.

### 4.4 The locked-file mechanism — IMPLEMENTED

`docs/architecture/locked-files.json` holds `about`, `patterns` (35 glob patterns) and `files` (80 path → SHA-256
entries). `tests/architecture/test_locked_files.py` fails when a locked file's bytes change, when a new file appears
under a locked pattern, or when one disappears; the refresh is deliberate and explicit
(`UPDATE_LOCKED=1 uv run pytest tests/architecture/test_locked_files.py`), and a change needs the owner's approval, its
own pull request and a CHANGELOG entry. Two governance classes are distinguished: **SME** (rulesets, requirement
templates, the parameter registry, the slot catalogue and metadata, MS-01) and **core** (CPF schema and builder,
harvested PK-Sim names and units, acceptance, MAP, split, diagnostics, M15, reproducibility, both audit chains,
signatures, auth, migrations, the engine scripts and golden gate, the Dockerfile, CI, `boundaries.toml`, `CLAUDE.md`).

**Three gaps in the lock, verified:** (a) **seven science rulesets in `packages/project-model`** —
`source_selection.yaml`, `evidence_grading.yaml`, `fit_bounds.yaml`, `client_reconciliation.yaml`,
`intake_rules.yaml`, `m15_draft.yaml`, `dataroom/dataroom_rules.yaml` — each declare owner-approval governance in
their own headers and **none is locked**; an eighth, `dataroom/dataroom_layers.yaml`, carries no `status:` line at
all. These decide which source a model input keeps (D-32), the A–D evidence grade, proposed fit bounds, client-value
reconciliation, intake landing rules and the ICH M15 draft ratings. (b) `packages/pbpk-domain/schemas/cpf.schema.json`
is **not** locked and is stale (§25.4, C-03 below). (c) The 17 reading checklists are unlocked **by design**, but do
have a content-hash control pinned in a test — the pattern the seven above lack.

### 4.5 The Data room, module by module

The Data room is screen 1, the entry point for every client delivery, **and the repository's current priority
workstream** (tasks T73–T90, "reproducible, complete reading of a delivery"). It is also the largest single
subsystem outside the web app: **36 files, 16 799 lines** (34 Python modules at 16 403 lines, plus two YAML rulesets), under
`packages/project-model/src/modeler_project/dataroom/`. It gets its own map here because its size and its rate of
change make it the part of the system most likely to have moved since this commit.

| Module | Lines | Responsibility |
|---|---|---|
| `assemble.py` | 2 956 | The room put together: from the agents' descriptions and quoted facts to every value with its source. The single largest module in the repository, and where the validation set's F1–F3 defects (an fu read from a percent-and-fraction quote, a duration read as a meal time, decimal-comma demographics) were found and fixed |
| `publish.py` | 1 503 | **Send to the model** — the signed hand-off. Lists every blocker *before* the signature is asked for, and is idempotent per press |
| `clinical.py` | 1 162 | A clinical study assembled from the cells code read |
| `checklist.py` | 863 | What the question needs: the requirement drafts per context of use |
| `file_readings.py` | 846 | **Frozen file readings** (T73) — one complete, immutable record per file, so a re-run reads the same bytes the same way |
| `slot_review.py` | 742 | The room as the review queue (T17): accept, or pick one, with the person as author |
| `model.py` | 711 | What the room holds and shows: every value with its source |
| `invitro.py` | 614 | In vitro data from the cells code read |
| `synthetic.py` | 531 | A synthetic delivery for the room — **software test data, explicitly never a real study** |
| `extract.py` | 515 | **Code reads what an agent described** — the boundary where a description becomes a checked value |
| `store.py` | 470 | The room's own per-project store, with "no path is built from input that is not a checked sha256" |
| `observed.py` | 430 | Observed data that know their statistic |
| `code_readers.py` | 416 | What code can read reliably with no agent asked (T76) |
| `cdisc.py` | 413 | **CDISC datasets described by code — no agent is asked for a table** (PC, EX, DM, PP) |
| `dosecard.py` | 367 | The dose in both bases, salt and free base. The 2026-12-11 blocker (N-01) lives here |
| `withheld.py` | 359 | **D-15 in the room**: what stays out until the MAP is signed |
| `reproduce.py` | 304 | The client's own NCA reproduced, and its method found |
| `layout.py` | 303 | Where the page shows each part of a room |
| `administration.py` | 291 | How each arm was given, from the arm's own words: route, infusion duration, form |
| `drafts.py` | 246 | The requirement drafts per context of use (D5) |
| `dataroom_layers.yaml` | 241 | The room's groups and sections. **version 0.3, and the only one of these YAML files with no `status:` line** |
| `elimination.py` | 215 | The elimination pathways derived from what the files state (T1b) |
| `bestats.py` | 202 | A study's average bioequivalence, computed by code |
| `scoring.py` | 201 | The room's values in the value scorer's long form |
| `doc_types.py` | 197 | A file's document type(s), by code (T74) |
| `reading_checklists.py` | 193 | What a complete reading of a document type gives (T75) |
| `detectors.py` | 186 | Checks across a delivery that no single table holds — including the personal-data and named-simulator detectors (§14.5) |
| `rules.py` | 181 | The typed loader for `dataroom_rules.yaml` |
| `flags.py` | 175 | **Exclusions flagged, never deleted** |
| `reading_changes.py` | 168 | A project changing which reading of a file it uses |
| `reading.py` | 165 | Reading a project's uploads into the room |
| `layers.py` | 155 | Where each value is shown: groups and sections |
| `dataroom_rules.yaml` | 155 | **Every rule and tolerance the room judges a client's data with** — version 0.4, `status: UNVERIFIED`, **and not locked** (§4.4 gap (a)) |
| `answer_cache.py` | 152 | An agent's answer for one file, kept exactly |
| `__init__.py` | 133 | The public surface: "from any client delivery to an evidence report and traced PK-Sim inputs" |
| `memo.py` | 38 | An exact memo of a pure computation the rebuild repeats |

**What the structure tells an architect.** Three design rules are visible in the module names alone, and each is
load-bearing for the governance claims in §15:

1. **Code reads, agents describe.** `code_readers.py`, `cdisc.py` and `extract.py` exist precisely so that the
   model's output is a *description* and the number comes from a cell. `cdisc.py` goes furthest — a CDISC transfer
   is described by code with **no agent asked at all**.
2. **A reading is a frozen, addressable artifact.** `file_readings.py` plus `reading_changes.py` plus
   `answer_cache.py` plus `memo.py` are four separate mechanisms for the same property: re-running the room must
   not silently produce a different answer. This is the T73–T90 workstream, and it is the part of the system where
   the repository's own validation log records the most defects found and fixed.
3. **Nothing is deleted and nothing is silent.** `flags.py` (exclusions flagged, never deleted), `withheld.py`
   (D-15), and the publish gate that lists blockers before asking for a signature.

**The honest caveat on this subsection:** of these 36 files, this inspection read `delivery_map.py`'s sibling
`detectors.py`, `store.py` and the stage definitions directly, and characterised the rest from their docstrings,
sizes and the tasks that produced them. For a subsystem under active change, treat the table as a map, not a survey.

### 4.6 The three subsystems §4.2 only names: intake, storage and the API

**`packages/data-intake` (22 201 lines, 44 modules) — deterministic reading, and it may not call an LLM.**
The package's own flow: *"store the untouched file in the raw vault → read it into a grid that keeps every cell
reference → apply a confirmed mapping recipe → validate → canonical records that point back to their source cells."*

| Layer | Modules | What it guarantees |
|---|---|---|
| **Parse once** | `source/parse.py` (276) and nine format readers: `pdf.py` (957, pdfplumber — words with boxes, ruled tables with cell boxes, images, OCR need), `docx.py` (358), `workbook.py` (235, `.xlsx`/`.xlsm` openpyxl + `.xls` xlrd, "cells kept as they are stored… a number's shortest round-trip form, never its display"), `sas.py` (76, `.sas7bdat` and SAS transport — CDISC SDTM/ADaM), `pptx.py` (121), `numbers.py` (67, Apple Numbers), `delimited.py` (126), `text.py` (71), `archive.py` (115, ZIP with one nested level) | `parse_document` is **total for content**: whatever the bytes hold it returns a document whose `state` says what was read (`read`, `partly_read` naming what was not, …) |
| **Locate** | `source/regions.py` (649), `source/roles.py` (177), `triage.py` (143), `anchors.py` (332) | an **anchor** is immutable for one `(file sha256, parser, parser version)` and stored as text: `sha256 "@" parser "/" version "#" locator` |
| **Resolve** | `source/resolve.py` (419) | an anchor read back, re-checked after a re-parse; "places are compared by identity, never by box" |
| **Map** | `mapping/` — `execute.py` (924), `rules.py` (647, "rules before the LLM"), `validate.py` (507), `reading.py` (689), `prose_check.py` (485), `redact.py` (86), `fingerprint.py` (57) | **`redact.py` is the digit-redaction guarantee of §13.1 item 3**, exactly: "each maximal run of digits (after NFKC) becomes `#`, separators kept, the result cut at 40 characters". `validate_spec` re-reads *every* constant and unit from **this** region's own cells, so a cached mapping cannot carry another file's numbers |
| **Read for the room** | `room.py` (615), `room_specs.py` (205), `document_reading.py` (259), `code_readers.py` | `read_delivery` returns one `RoomFile` per real file, archives unpacked |
| **Guided and template paths** | `client_template.py` (362, "a file read with no AI and no ambiguity"), `sheet_form.py` (615), `recipe.py`, `recipe_review.py`, `apply.py` | the column list in `client_template.py` "is the single source of truth: the downloadable template is built from it" |
| **Quality and provenance** | `citations.py` (39), `cleaning.py` (156, what code left out and changed, cell by cell — "nothing silently"), `reading_quality.py` (64, **UNVERIFIED** reading parameters "set 2026-11-29 on made-up scans, to be checked on real ones"), `vault.py` (77, write-once content-addressed), `validate.py` (89, "problems are reported, never silently fixed") | — |
| **OCR** | `ocr.py` (174) | RapidOCR, ONNX models shipped in the wheel, **CPU only, nothing sent off the server** |
| **To the engine** | `pksim.py` (212) | canonical records → PK-Sim `ObservedData`, "structure mirrors observed data in the OSP reference models" |

**`packages/storage` (2 509 lines, 8 modules)** — `audit.py` (128, the hash chain), `part11.py` (614, the Postgres
Part 11 store), `filestore.py` (203, **the read/write store actually in use**, "the same `ReadStore`/`WriteStore`
protocols are what the Postgres read/write tables implement later without changing any caller"), `records.py` (178,
the typed read-model records several processes share), `jobs.py` (154, **file-based leases** so "a second API worker
could start the same job again" cannot happen), `objects.py` (96, presigned per-job URLs — "the orchestrator holds the
MinIO/S3 credentials; engine pods never do"), `tenancy.py` (18), `db/` (358).

**`services/api` (41 437 lines, 74 modules).** Beyond the routers §3.4 counts, the modules that carry logic a new
layer must respect: `deps.py` (what every router shares), `run_guard.py` (178, §5.3), `auth.py` + `memberships.py` +
`ownership.py` (*"only a project's owner changes it"*), `compliance/signatures.py`, `part11.py`, `audit_masks.py`
(298 — **the audit trail as a reader may see it under D-15**, masking digits of a blinded study's reasons),
`room_cache.py`, `jobs.py`, `dataroom_runs.py`, `intake_jobs.py`, `intake_pipeline_jobs.py`, `compound_jobs.py`,
`agent_jobs.py` (655, the one agent seam), `execution.py` (37, the one orchestrator seam), `doctor.py`,
`engine_check.py`, `keycloak_admin.py` + `keycloak_connect.py`, `platform_settings.py` (743), `settings_rewrite.py`,
`stored_records.py`, `results/ingest.py` + `results/query.py` (DuckDB over Parquet), and **`views/` — 20 modules,
≈4 000 lines of response models**, one per router, because "every route of every router must answer with a pydantic
model" (§3.4). `delivery_routes.py` alone is **2 120 lines** across 23 routes.

### 4.7 Where to start reading, for an architect

| Question | Read |
|---|---|
| What is the product meant to do, scientifically? | `docs/PBPK_MODELING_WORKFLOW.md` (MS-01) — 504 lines, the whole operating procedure |
| What is the MAP? | `packages/pbpk-domain/src/pbpk_domain/campaign/map.py` |
| What is the RUN? | `services/orchestrator/src/modeler_orchestrator/local_runner.py` (`LocalExecutor.run`, line 444) and `campaign_activities.py` |
| How does a model reach the engine? | `packages/pbpk-domain/src/pbpk_domain/cpf/build.py` → `snapshot/builder.py` → `services/engine-worker/r/run_job.R` |
| How is a parameter fitted? | `campaign_activities._build_fit_request` → `pbpk_domain/fit_spec.build_fit_spec` → `r/run_pi.R` |
| What can the product actually do per application? | `packages/project-model/src/modeler_project/plan.py:296-318` (`APPLICATION_SUPPORT`) |
| What is still unverified? | every `rulesets/*.yaml` header, `docs/SME_SIGNOFF.md`, and §15.2 below |
| What has actually been run on PK-Sim? | `validation/RUNS.md`, `validation/FINDINGS.md`, `validation/walkthroughs/` |

---

## 5. End-to-end user journey

### 5.1 The three product screens

T92 (merged and deployed) reduced the product to three screens, with HTTP 308 redirects off the old addresses
(`apps/web/next.config.mjs:16-27`):

**Data room** (`/projects/[id]/dataroom`) → **MAP** (`/projects/[id]/map`) → **Run** (`/projects/[id]/run`).

Two older surfaces remain reachable and are still needed for some steps: **Start** (now `?section=question` in the
room) and **Inputs** (`/projects/[id]/inputs`), which T18c kept deliberately as the after-send record page.

### 5.2 What an operator can actually perform today, step by step

| # | Step | Endpoint | Status |
|---|---|---|---|
| 1 | Create the project — drug name, proposal and client files in one drop; the creator becomes member **and owner** | `POST /api/v1/projects:initiate` (`brief_api.py:292-363`, owner set at `:336`) | **IMPLEMENTED** |
| 2 | Upload a client delivery; the Data room run starts at once | same call `:341-343`, or `POST …/dataroom/uploads`, `POST …/client-data` | **IMPLEMENTED** |
| 3 | Read, extract and decide — files read by code (OCR for scans, CDISC SAS transport, delimited exports); tables described by agents and executed by code; conflicts settled; mappings approved or rejected with audit | `POST …/dataroom/run` (`dataroom_api.py:278-298`), `…/settle`, `…/decisions/{id}`, 23 `…/delivery/*` routes | **IMPLEMENTED** |
| 4 | **Send to the model** — signed, with blockers listed *before* the signature is asked | `POST …/dataroom/publish` (`dataroom_api.py:617-697`): 409 `NOT_READY` with blockers at `:652-655`, step-up `:656`, a `dataroom-publication` signature over the basis hash `:665-669`, idempotent per press | **IMPLEMENTED** |
| 5 | Assemble the CPF from the accepted evidence; settle slot candidates; readiness check | `POST …/inputs:assemble` (`inputs_api.py:243-250`), `PUT …/inputs/choices`, `POST …/slots:verify` | **IMPLEMENTED** |
| 6 | **Generate and sign the MAP** (MIDD lead = `modeler-reviewer`) | `POST …/plan:sign` (`plan_api.py:606-685`): refuses a STALE plan `:616`, refuses re-signing unchanged `:620`, generates deterministically `:625`, supersedes on deviation `:628-636`, step-up `:639`, signs the **content hash** `:641-644`, audits `:645`, stages `prep/{project}/plan-v{n}/{cpf,map,observed}.json` `:655-665`, records the MAP artifact `:674-680` | **IMPLEMENTED** |
| 7 | Start the campaign, behind four run-integrity gates | `POST /api/v1/projects/{id}/campaigns` (`campaign_api.py:44-83`) | **IMPLEMENTED** — but see §5.4 |
| 8 | Follow it stage by stage; take signed escalation decisions | `POST …/stages/{stage}/escalation:resolve` (`escalations.py:219-284`): 409 if already decided, refuses `approve` on non-real data, guardrails, **then** step-up + sign + audit, **then** apply | **IMPLEMENTED** |
| 9 | Download the report and submission package | `GET /api/v1/campaigns/{id}/package` (`read_api.py:198-215`), `…/package/{artifact}` `:218-237` — the zip is refused unless the reproduction passed (D13) | **PARTIALLY IMPLEMENTED** |

### 5.3 The four run-integrity gates — IMPLEMENTED

`services/api/src/modeler_api/run_guard.py`, all four applied at `campaign_api.py:50-53`:

1. **A signed MAP for this project** (`:117-123`). `map_signed` (`:80-114`) requires the MAP to be one the server
   itself staged under `<tenant>/prep/` — the comment is explicit: *"an uploaded copy marked SIGNED is never a signed
   MAP"* (`_staged_map_file:68-77`) — then scans the audit chain for a `signature.create` under `"{project_id}/"`.
2. **Signed stage budgets** (`:126-131`).
3. **The CPF matches its MAP** (D-36) (`:134-154`).
4. **One campaign at a time**, checked and written under a cross-process `file_lock` held across both (`:163-177`).

**Gates 1–3 are no-ops in a `development` deployment** (`:119`, `:128`, `:137`) — a deliberate development
affordance that an architect must not mistake for the production posture.

### 5.4 Two honest qualifications on step 7, and one on step 9

- **The default engine is a software fixture.** Playwright and local development point `MODELER_ENGINE_COMMAND` at
  `deploy/dev/stub_engine.py` (`apps/web/playwright.config.ts:26`). The web app labels this unavoidably —
  `apps/web/lib/run-plan.ts:129-138` renders "software fixture, not a PK-Sim result", "engine not recorded" and
  "TEST ONLY: no real observed data" — which is a genuine strength, but it means **the default journey produces no
  PBPK evidence**.
- **Two campaign doors coexist on the Run screen, deliberately** (`run/page.tsx:31-33`, "the owner's hold,
  2026-12-11; D3 undecided"): `RunStart.tsx` posts the MAP's own staged campaign body with no further signature, for
  Data-room projects; `RunCampaignButton.tsx` runs prepare → show → MIDD-lead signature → start, for hand-uploaded
  studies. Both land on the same gated endpoint.
- **Step 9 is PARTIAL because the MAR is not signed.** `docs/CONTINUATION_PACKAGE.md:1006` lists the open S7 items as
  the **MAR signature** and M15 influence/consequence capture. The package downloads; the report inside it carries no
  signature — the first thing a regulator would look for.

### 5.5 The journey has never been completed by a user

`docs/plans/TRACKER.md`, Current focus, verbatim:

> "One project end to end in the web app, as a user: upload → Data room → Send → Inputs → MAP signed → PK-Sim
> snapshots → campaign runs on real PK-Sim → results shown. **It has never been done once from the user's side.**"

The end-to-end browser spec `apps/web/e2e/dataroom-to-map.spec.ts` covers **six of the nine steps** in one test —
create (`:34-37`) → upload (`:41-45`) → read and decide (`:41-69`) → signed send (`:70-101`) → Inputs (`:102-159`) →
MAP signed, with the stored JSON re-read off disk and asserted (`:160-217`) → campaign driven to a terminal state
with `fit perm.intestinal` (`:243-258`) — and **stops before the report**. No specification reaches a package from a
campaign it ran: the report tab is exercised only against a campaign hand-written into the read root.

### 5.6 Project lifecycle diagram

```mermaid
stateDiagram-v2
  direction TB
  [*] --> P0_Initiate
  P0_Initiate: P0 · Initiate<br/>proposal + drug + client files, one upload<br/>creator becomes owner · DOCUMENT artifacts
  P0_Initiate --> P1_Room

  state "Data room (screen 1)" as P1_Room {
    direction LR
    Read: read every file by code<br/>OCR · CDISC XPT · delimited
    Describe: agents describe tables<br/>code executes the MappingSpec
    Check: deterministic checks<br/>analysis sets · NCA · dissolution · BE
    Decide: a person settles each decision<br/>conflicts · dose basis · solubility
    Question: the question card<br/>applications · ICH M15 ratings
    Read --> Describe --> Check --> Decide --> Question
  }

  P1_Room --> Send: every blocker cleared
  Send: Send to the model<br/>SIGNED (step-up) · basis sha256<br/>BLOCKED if any arm cannot be built
  Send --> P4_Inputs
  P4_Inputs: P4 · Inputs<br/>CPF assembled from accepted evidence<br/>slot review · readiness gate · GFR ceiling read from PK-Sim
  P4_Inputs --> P5_MAP: readiness passes

  state "MAP (screen 2)" as P5_MAP {
    direction LR
    Plan: ModelPlan from the MS-01 default<br/>split · roles · estimation plan · bounds
    Review: review table · credibility<br/>limitations · applications
    Sign: generate_map() then SIGN<br/>content hash frozen · campaign inputs staged
    Plan --> Review --> Sign
  }

  P5_MAP --> P6_Run: MAP SIGNED
  P6_Run: Run (screen 3)<br/>campaign S0 → S7 on the signed MAP
  P6_Run --> Escalated: a stage exhausts rounds,<br/>budget or permitted actions
  Escalated --> P6_Run: signed decision<br/>retry · accept_best · abort
  P6_Run --> Gate: S4/S5 passed
  Gate: AWAITING_SIGNATURE<br/>evaluation signed before S6 (MS-01 §4 S6, D5)
  Gate --> P6_Run: signed
  P6_Run --> S7: S6 complete
  S7: S7 · package<br/>MAR · M15 table · bundle<br/>fresh-engine re-run compared at 1e-6<br/>zip released only if reproduction passed
  S7 --> [*]

  note right of P5_MAP
    Revising a signed MAP creates a NEW version
    that supersedes it (D-14); campaigns bound to
    the old hash are invalidated.
  end note
  note right of S7
    MAR signature and M15 influence/consequence
    capture are NOT implemented (S7 "Partial").
  end note
```

---

## 6. Scientific engine integration

### 6.1 What the engine is, exactly

| Component | Version | Pinning |
|---|---|---|
| `ospsuite` (R) | **12.4.4** → PK-Sim **12.3.173** | installed from release commit `4f37d444…` with `sha256sum -c` (`Dockerfile:50,61`) |
| `ospsuite.parameteridentification` | **2.2.0** | from tag `v2.2.0`, commit `cb9e9e58…`, verified by a **per-file source-tree hash** `61d886a6…` because "GitHub's archive bytes are not promised stable, the files are" (`Dockerfile:47,53,68-69`) |
| `rSharp` | **1.2.2** | from tag `v1.2.2` (2.x needs .NET 10) |
| R | **4.6.1** | `rocker/r-ver` base |
| .NET runtime | **8** | `dotnet-install.sh --runtime dotnet --channel 8.0` |
| OS / arch | Ubuntu 24.04 (noble), `linux/amd64` | `--platform linux/amd64` |

A post-install assertion fails the build if any version drifts: *"an image that is not the qualified engine must never
be produced"* (`Dockerfile:40-47,74-77`). Upstream drift is actively **refused** — the r-universe now serves ospsuite
12.4.5 and PI 2.3.0, both rejected by the version check.

**The platform never links against engine code.** `services/engine-worker/src/modeler_engine/runner.py:5` states the
reason: the GPLv2 boundary. The only coupling is a subprocess and one JSON file.

### 6.2 The invocation contract — IMPLEMENTED

```mermaid
sequenceDiagram
  autonumber
  participant EX as LocalExecutor<br/>(orchestrator, L5)
  participant AC as campaign_activities<br/>build_round_snapshot / prepare_round_job
  participant D as pbpk_domain<br/>cpf.build + snapshot.builder (L0)
  participant R as EngineRunner<br/>modeler_engine.runner
  participant FS as job dir<br/>(temp, per job)
  participant PK as PK-Sim<br/>Rscript run_job.R (ospsuite 12.4.4)

  EX->>AC: build_round_snapshot(RoundContext)
  AC->>AC: load CPF + signed MAP (file://), validate
  AC->>D: build_stage_snapshot(cpf, scenarios of this stage)
  D-->>AC: Snapshot (PK-Sim project snapshot JSON, Version 80) + BuildReport
  Note over D: raises rather than guesses:<br/>ParameterPathError · BindingError ·<br/>FormulationError · ScenarioBuildError
  AC->>AC: write snapshot atomically, hash the EXACT FILE BYTES<br/>(not the canonical content hash — the runner re-verifies bytes)
  AC-->>EX: RoundBuild{snapshot_uri, snapshot_sha256, needs_fit, fit_request, notes}
  EX->>AC: prepare_round_job(ctx, build)
  AC-->>EX: EngineJob{job_id, tenant_id, task:"simulate", inputs[], outputs_uri, options, timeout_s}
  EX->>R: engine(job)
  R->>FS: mkdir inputs/ outputs/ ; download each input
  R->>R: sha256 each input — MISMATCH ⇒ InputIntegrityError<br/>(outputs/ is never created)
  R->>FS: write job.json {job_id, task, inputs[{name,path,sha256}], options, outputs_dir}
  Note over R,FS: tenant_id, outputs_uri and the timeout are DELIBERATELY NOT written:<br/>the engine knows nothing of tenancy, storage or deadlines
  R->>PK: <command> <abs job.json><br/>env ALLOW-LISTED (9 vars) · start_new_session=True
  PK->>PK: re-verify every input sha256 inside the engine
  PK->>PK: initPKSim() for model-building tasks only
  PK->>PK: runSimulationsFromSnapshot(exportCSV=TRUE, exportPKML=…)
  PK-->>R: stdout "PROGRESS <frac>" / "WARNING <text>"
  R-->>EX: on_heartbeat(progress) every ~15 s
  PK->>FS: outputs/ — engine_manifest.json, profiles.json, results.csv,<br/>pk_analyses.csv, *.pkml, parameters.json …
  PK-->>R: exit 0
  R->>FS: hash and upload every file under outputs/
  R-->>EX: EngineManifest{status, engine_id, image_digest, inputs{}, outputs[],<br/>warnings[], engine_info(sessionInfo), stderr_tail}

  alt exit != 0
    PK-->>R: non-zero
    R-->>EX: EngineFailedError (stderr tail, 4 KB) — OUTPUTS DISCARDED, not uploaded
  else timeout
    R->>PK: SIGTERM to the process group, SIGKILL after 5 s
    R-->>EX: EngineTimeoutError
  else cancelled
    R->>PK: kill group
    R->>FS: upload partials under <outputs_uri>/cancelled
    R-->>EX: manifest status "CANCELLED"
  end
```

**Job directory** (`runner.py:101-143`): `<tmp>/{job.json, inputs/<bare file name>, outputs/}`. An input `name`
containing a path separator is rejected (`:111-112`). **Every input is sha256-verified twice** — on the host before
execution (`:116-117`, with a test asserting `outputs/` is never even created on a mismatch) and again inside the
engine (`run_job.R:35-44`).

**Environment is allow-listed, not inherited** — `_PASSTHROUGH_ENV = ("PATH","HOME","LANG","LC_ALL",
"LD_LIBRARY_PATH","DOTNET_ROOT","R_LIBS","R_LIBS_USER","TMPDIR")` (`runner.py:28`), so object-store credentials
cannot reach the engine.

**Eight tasks** (`modeler_contracts/runs.py:13-16`), all implemented in `run_job.R`; an unknown task stops loudly:
`simulate`, `dry_run`, `convert_to_project`, `pk_analysis`, `parameter_identification`, `population`, `sensitivity`,
`batch`.

**Timeouts** default to 600 s and are set per call: 600 for a round simulate, 900 for a VPC population, 1800 for
sensitivity / S7 re-run / project conversion, 3600 for the S6 uncertainty batch, `budget − reserved` per PI start,
7200 for a reference evaluation. Temporal maps all three engine error classes to **non-retryable** application errors.

**Engine discovery is a port, not an import**: the worker registers `subprocess = modeler_engine.runner:subprocess_engine`
under the `modeler.engines` entry point (`services/engine-worker/pyproject.toml:15-16`), loaded by
`modeler_contracts.ports.engine_factory`.

### 6.3 Building blocks and how they are represented

The CPF is turned into a **PK-Sim project snapshot JSON, `Version: 80`** (harvested, not assumed:
`golden/catalog.json` `engine.snapshot_version`, pinned by `tests/test_engine_catalog.py:29-31`;
`ARCHITECTURE_PACK.md:110` documents "Version 80 = v12, 81 = v13"). `packages/pbpk-domain/src/pbpk_domain/snapshot/models.py`
is a typed view over that JSON that **allows extra keys and serialises only fields that were set**, so a parse→dump
round trip never introduces a key PK-Sim did not write.

| PK-Sim building block | How the product produces it |
|---|---|
| **Compound** | `_compound_from_cpf` (`cpf/build.py:494`) from the CPF's `phys.*`, `bind.*`, `perm.*`, `dist.*`, `cmpd.*` records at harvested PK-Sim parameter names; processes from `elim.*` / `transp.*` via the harvested `PROCESS_PARAMETERS` table (18 process types) |
| **Individual** | `_subject_spec` (`campaign/round_build.py:90-111`) from the study's `Demographics` — population, sex, age, and study-mean weight/height written into `OriginData`; a published model's own individual (physiology, expression, **and its `Seed`**) is reproduced verbatim when importing a reference model |
| **Population** | built in the engine by `createPopulationCharacteristics` + `createPopulation` from a demographic spec, or loaded from a `population.csv` (`run_job.R:215-285`) |
| **Formulation** | `cpf/formulations.py` — Dissolved, Weibull (t50 / shape / lag at harvested `Events|<protocol>|<formulation>|…` paths), particle dissolution, particle bins |
| **Protocol / schedule** | `_schedule` (`round_build.py:114-135`) — single dose, a named `DosingInterval` **only** for harvested values (`{24.0: "DI_24", 12.0: "DI_12_12"}`, "never invented"), or explicit dose phases |
| **Observers / analytes** | for a model system, copied **verbatim** from a published `ObserverSets` document, "never composed here" (`system.py`, owner decision 4) |
| **Events (meals)** | every meal as the study gave it, with its PK-Sim meal template and changed values |
| **Expression profiles** | from the harvested `data/expression_library.json`; a molecule absent from it **cannot be placed and S0 says so** — "a process without its protein silently eliminates nothing" |

### 6.4 Parameter paths, units and the two historical defects

**Paths are harvested.** `pksim_paths.py:1-26` records its provenance: *"HARVESTED from a real exported simulation on
the Linux engine (`getAllParameterPathsIn` on `example_snapshot-IV.pkml`, ospsuite 12.4.4, adt-server, 2026-09-18)"*,
and it records a corrected assumption: *"Before this harvest transport, inhibition and induction were assumed to share
the metabolism container; **they do not**."* Six path shapes are supported; anything else raises `ParameterPathError`.

**Units** are converted once, into the unit PK-Sim stores (`parameter_units.py`, 8 families). An unrecognised unit
raises "because a silent unit mismatch corrupts every ratio computed from it" (`units.py`). Observed profiles are
normalised to PK-Sim's own comparison units (µmol/l over minutes) before any comparison.

**Defect (a) — an unbound process parameter once left the model with no clearance.** Five layers of guard:
1. `cpf/build.py:600-608` — any `elim.*`/`transp.*` record that nothing placed goes to `unresolved`. The comment:
   *"without this it would be dropped in silence and the model would simply not eliminate the drug."*
2. `unplaceable_parameters(cpf)` (`build.py:151-157`) — "a missing clearance makes every exposure wrong while the run
   looks valid, so a campaign must not start with any"; called by the S0 gate at `campaign_activities.py:149`.
3. The round records `"NOT PLACED IN THE MODEL: …"` (`round_build.py:326-331`).
4. Registry 1.1 fixed the specific id: `elim.hepatic.total_cl` is now an `alias_of`
   `elim.hepatic.total.plasma_clearance`; the registry header records *"Before, a value under total_cl satisfied S0
   while nothing placed it, so the model could have no clearance."* Regression test at
   `tests/test_parameter_registry.py:134-150`.
5. An incomplete process returns `None` rather than a half-built process.

**Defect (b) — a raw `ValueOrigin` label made PK-Sim drop the simulation.** `snapshot/models.py:21-25`, verbatim:
*"PK-Sim's ValueOrigin.Source is an enum; a value outside it makes PK-Sim silently reject the building block
(VERIFIED on the Linux engine 2026-09-17: a compound parameter with Source "measured" caused the whole simulation to
be dropped from `runSimulationsFromSnapshot`)."* `value_origin_source()` maps any label into the five-value enum
(unknown → `"Other"`) and coerces on construction, so a `Snapshot` object can never carry an invalid `Source`; the
exact label is preserved in the ValueOrigin *description* for the reviewer. Tests assert `"measured" not in sources`.

### 6.5 Model formats and whether a model can be reopened in native PK-Sim

| Format | Written by | Role |
|---|---|---|
| **PK-Sim project snapshot JSON** (`Version 80`) | the platform's own builder | the executable model definition, regenerated from the CPF — the engine *input* |
| **`.pkml`** (XML, OSP core) | PK-Sim, `runSimulationsFromSnapshot(exportPKML=TRUE)` | per-simulation executable model; what the PI, sensitivity, batch and population tasks consume |
| **`.pksim5`** (PK-Sim project) | PK-Sim, `loadProjectFromSnapshot(..., runSimulations=FALSE)` on task `convert_to_project` | *"the file a reviewer opens in PK-Sim"* — bundled as `pksim/<stem>.pksim5` by `package_activities.prepare_project_jobs:309-330` |

**Answer: yes, with real evidence — in three forms, with two honest caveats.**

1. **Per-fixture load proof.** `golden/catalog.json` records 5 snapshots each with `roundtrip_ok: true`, harvested
   2026-09-15 on Linux; `tests/test_engine_catalog.py:33-37` pins the invariant "every reference snapshot must load in
   the engine on Linux".
2. **Structural round trip.** `golden/golden_roundtrip.R:53-77` runs snapshot → `.pksim5` → snapshot and performs a
   **content comparison** over Compounds, Individuals, Protocols, Formulations, Simulations and ObservedData by name,
   failing on anything lost. This is part of the gate that blocks image publication.
3. **Numeric round trip against published models.** `golden/reference_compare.R` exports both the published OSP
   simulation and the pipeline's regenerated one to pkml, re-samples both on the same grid with the published one
   shifted by its dose offset, and compares at **1e-6 of the published peak**, plus an input-level parameter diff.
   23 CI tasks across 13 OSP models (`.github/workflows/reference-models.yml:40-73`). Recorded outcomes
   (`CHANGELOG.md`, the only place they survive): Dapagliflozin "25 of 34 identical within 1e-6 of the peak, 3 within
   1e-3, 6 labelled by design" (`:14213`); run 33 "Voriconazole 2/2, Clarithromycin 17/17, Digoxin 44/44 identical …
   Residuals of 1e-6 to 4e-4 remain unexplained" (`:15945-15952`); run 35, the last full run, "every round-trip pair
   identical, within 1e-3 of the peak, or labelled by design" (`:15935`).

   The round trip is also **what found real defects**, which is the strongest argument that it is a live check and not
   a formality: "the model regenerated from a published CPF was not the published model" (`:16416`), Midazolam oral
   curves 1.4–3.7× the published ones (`:16393`), Dabigatran oral 2-fold (`:16190`), missing compound settings making
   every Ketoconazole curve ~2 % of the published one (`:15939`), the water volume given with each oral dose
   (`:15969`), and several administrations at one moment being read as one dose (`:15956`).

**Caveat 1 — `.pksim5` generation has not been exercised in a real campaign.** `docs/CONTINUATION_PACKAGE.md` §4.1,
S7 row, says so itself: "the PK-Sim project of each bundled simulation (`pksim/*.pksim5`, engine
`convert_to_project`; **not yet run in a campaign on the server**)".
**Caveat 2 — no round-trip result file is committed.** `reports/reference/`, where the driver writes the per-pair
JSON and summary, does not exist in the working tree; `roundtrip.json`, `golden_report.json`, `benchmark.json` and
`pi_result.json` are CI artifacts only. A reviewer wanting to audit the round trip must re-run CI on a Linux host.
`reference_compare.R` also **exits 0 on any difference** — a regression is caught only if someone reads the summary —
and the reference workflow no longer runs on push.

### 6.6 MoBi — NOT FOUND in code; DOCUMENTED ONLY / PLANNED (P2)

An exhaustive search across `*.py`, `*.R`, `*.ts`, `*.tsx`, `*.json`, `*.yaml`, `*.toml` and the Dockerfile — excluding
vendored upstream OSP reports, golden fixtures and the archived design review — finds **no MoBi code, adapter, file
format, engine task or dependency**. What exists:

- `docs/ARCHITECTURE_PACK.md:19` (assumption A2): the only mechanistic engine is "the open-source OSP Suite
  (PK-Sim + MoBi)".
- **APP-17** (`:82`): PK/PD via "MoBi extension of the PK-Sim model (reactions, observers), or sequential PBPK→PD in R
  (rxode2)".
- **F-306** (`:199`): "PK/PD coupling (MoBi module or sequential R PD) | Workflow | **P2** | XL | phase 3".
- **F-308** (`:201`): "Biologics template (large-molecule, FcRn, TMDD via MoBi) | Workflow | **P2** | XL | phase 4".
- Also `:74` (APP-09 lactation needs a MoBi extension), `:81` (APP-16 TMDD via MoBi), `:114` ("`.pkml` … MoBi hand-off
  for PK/PD extensions"), `:157` (tool row), `:749` (GPLv2, legal review `[VERIFY]`), and open question **Q8** at
  `:952`: *"PK/PD scope: MoBi module coupling vs R-side PD (rxode2) — which will customers accept in submissions?"* —
  still unanswered.
- **One label in code**: `packages/project-model/src/modeler_project/feasibility.py:224-226` —
  `if brief.value("scope.pd") is True: add(FeasibilityLine(feature="PK/PD", needed_because="scope.pd",
  status="NOT_SUPPORTED", route="MS-01 §6.9: a MoBi PD module, out of v1.0"))`. Two further mentions at `:37`
  (the `route` field's docstring) and `:186-187` (a route PK-Sim does not model).
- Two DRAFT requirement checklists (`requirement_drafts/dermal.yaml:14,171`, `ocular.yaml:15,144`) name "a MoBi model
  or another engine" as **the engine decision** — i.e. undecided.
- One detector regex that recognises the *word* "MoBi" in a client document as a named simulator, alongside Simcyp,
  GastroPlus, DDDPlus and Phoenix NLME (`dataroom/detectors.py:33`).
- MS-01 reserves the `pd.*` parameter family for "MoBi module parameters" and marks it "Out of scope for MS-01 v1.0"
  (`docs/PBPK_MODELING_WORKFLOW.md:123`, §6.9 at `:439`). In code `pd.` appears only as an exclusion in a test.
- `docs/plans/2026-12-11-fitting-strategist-design.md:474-476` places "structures only MoBi can build" as gap **G21**,
  in scope but "closed after biologics", with the stop reason *"structure not expressible (needs MoBi, G21)"*.

**Verdict: the product refuses PK/PD at the feasibility gate rather than pretending to support it.** That refusal is
the whole of MoBi's presence in the implementation.

### 6.7 Where simulations can run — Linux only, enforced in code

macOS cannot run PK-Sim: `loadProjectFromSnapshot` **segfaults**, and the code says so with its verification —
`golden/golden_roundtrip.R:46-50` ("terminates R with a segmentation fault, also for OSP's own library snapshots,
**verified with Dapagliflozin-Model.json**"), `harvest_catalog.R:202-216` (skips the load on Darwin and records
`roundtrip_ok = NA`), `run_job.R:6` ("Linux/Windows only, not macOS"). The catalogue's platform is asserted to be
Linux by a test. Three hosts are used: the Ubuntu server's own PK-Sim installation (Xeon Silver 4510, 48 cores), the
pinned Docker image, and the Mac via `deploy/dev/docker_engine.sh` — which is **not a fixture**: it runs the real
`run_job.R` in the real image and says so, with the caveat that the image is not the qualified, digest-pinned one.

### 6.8 Benchmarking — measured once, carried as a literal

`r/benchmark.R` measures host and cores, an API-surface fingerprint of eight `ospsuite` functions, load / first-run /
repeat-median / pk-analysis seconds, one-core and parallel batch seconds per run with the speed-up, and a **real
two-simulation two-parameter Aciclovir fit** yielding wall seconds, evaluations and **seconds per evaluation**.

The planner consumes `seconds_per_simulation` (`fitting.py:72-139`; `runs.py:125` "from the engine benchmark on the
target hardware"). **But the value in use is a Python literal**: `FIT_SECONDS_PER_SIM = 0.506`
(`campaign_activities.py:68`). Its provenance is a genuine measurement — `docs/CONTINUATION_PACKAGE.md` §4.5, T-01,
2026-09-15 on the Xeon Silver 4510: 0.506 s per simulation, 0.4214 s/run single-core batch, **0.00555 s/run on 47
cores (75.9×)**, 0.36 s per PI evaluation. **`[DOC≠CODE]`** There is no `engine_benchmarks` table (the identifier
occurs once, in `ENGINEERING_PLAN.md:130`), no committed `benchmark.json`, and the documented ">20 % performance
regression fails" gate does not exist. New hardware or a new image silently inherits the old number.

### 6.9 The software fixtures — what they fake, and how a reader could be misled

| Fixture | What it is | How it could be mistaken for a simulation |
|---|---|---|
| `deploy/dev/stub_engine.py` (52 lines) | Handles `simulate` only. Reads the snapshot **only for simulation names**, then writes the *same* mono-exponential curve for every simulation (C0 = 60.0 µmol/l, t½ = 174 min, 12 fixed times). Manifest `{"engine":"stub"}`. Its own docstring: *"a demo aid, **not an engine** … must never be mistaken for a simulation result."* | It reproduces `profiles.json` exactly, including PK-Sim's unit string `µmol/l`, so it plots as a valid concentration–time curve. **The practical tell is that every compound looks identical.** It omits the CSVs, the pkml, `parameters.json` and the real manifest's version/platform/`sessionInfo()`. |
| `deploy/dev/analytical_engine.py` (301 lines) | *"This is NOT PK-Sim."* A one-compartment model built from the **actual CPF values** in the snapshot (MW, logP, fu, GFR fraction, CLspec, dose, route, infusion), `CL = fu×(gfr×0.125 + ΣCLspec×1.8)`, `V = 44×10^(0.15 logP)`; also *fits* by deterministic coordinate search and emits a `pi_result.json` with estimates, objective value and convergence. Manifest `{"engine":"analytical-stand-in"}`. | **The sharpest hazard in the repository:** with `export_pkml` it writes files named `<stem>-<name>.pkml` whose **content is JSON, not PK-Sim XML** (`:240-244`). A file inventory, or a reviewer scanning names, would infer PK-Sim; only the bytes reveal otherwise. Because it responds to real CPF values, its curves differ sensibly between compounds. |

**The guardrails that work.** Engine identity is derived from the command's basename, so *"no record of a fixture run
names PK-Sim"* (`runtime.py:60-85`): a fixture is recorded as `software-fixture:<name>`, never `ospsuite-12.4.4`. The
campaign monitor shows it; System status says *"a software fixture, not PK-Sim: its numbers are never PBPK results"*;
the validation pack's **PQ-01 fails** unless `engine_kind == "pksim"`; and the GFR-ceiling read refuses a non-PK-Sim
engine.

**The residual gap.** `RuntimeSettings.production_problems()` (`runtime.py:126-138`) checks only that
`MODELER_OBJECT_STORE_URI`, `MODELER_ENGINE_COMMAND` and a well-formed `MODELER_IMAGE_DIGEST` are *set* — it never
calls `engine_kind()`. **A production deployment pointed at `stub_engine.py` with a syntactically valid digest will
start.** The run is labelled and fails PQ-01, so this is detected after the fact rather than refused at startup.

### 6.10 Engine qualification — stops at `BUILT`

`services/engine-worker/src/modeler_engine/registration.py:19` defines
`REQUIRED_GOLDEN = ("roundtrip","pi_smoke","pi_relative_group","tasks")`; a missing or failed gate raises
`RegistrationError` — "image cannot be registered" — and CI writes `golden.json` only after every golden script exits
0 under `set -e`, then adds the Weibull verdict. The image is SBOM'd, cosign-signed and pushed by digest. **That part
works.**

**`[DOC≠CODE]`** What `docs/ARCHITECTURE_PACK.md` §5.8 (F-405) describes and the code does not do: `registration.py:70-72`
always emits `"status": "BUILT"` and `"qualified_contexts": []`; CI writes the record to a **file artifact**, never via
the API or the database; and the `engine_images` table (`services/api/migrations/0001_core.sql:23-31`) has **no
columns** for `benchmark`, `software_versions`, `catalog_sha256`, `platform`, `sbom_ref` or `golden`, so most of the
record could not be stored even if something inserted it. F-405 steps 4 (OSP qualification plans on a Windows pool),
5 (cross-version comparison report) and 6 (QA e-signature → `QUALIFIED`) are **NOT FOUND**. For an EMA-style
"platform qualified for the intended purpose" claim, this is the load-bearing hole.

---

## 7. Scientific computation inventory

Two columns matter throughout: **who computes it** (the engine, or the product independently) and **deterministic or
AI-mediated**. *Every computation in this table is deterministic.* No scientific number anywhere in this product is
produced by a language model — the agents propose text, positions and choices; code reads the numbers (§13).

### 7.1 Delegated to the engine (PK-Sim / `ospsuite`)

| Capability | Where invoked | Inputs → outputs | Method / library | Status | Verification evidence |
|---|---|---|---|---|---|
| Model construction from a snapshot | `run_job.R:184-189` task `simulate` | snapshot JSON → simulations + `.pkml` | PK-Sim template model, `runSimulationsFromSnapshot` | **IMPLEMENTED** | golden `tasks` + `roundtrip` gates; 16 OSP fixtures load |
| Simulation (ODE solve) | same | → `profiles.json`, `results.csv` | PK-Sim solver (per-simulation solver settings honoured) | **IMPLEMENTED** | reference round trip at 1e-6 of peak |
| PK-Sim project export | `run_job.R:204-205` task `convert_to_project` | snapshot → `.pksim5` | `loadProjectFromSnapshot(runSimulations=FALSE)` | **IMPLEMENTED**, not yet run in a campaign | `golden_roundtrip.R:53-77` content comparison |
| PK parameter calculation | `run_job.R:208-212` task `pk_analysis` | `.pkml` → `pk_analyses.csv` | `calculatePKAnalyses` (31 harvested PK parameter names) | **IMPLEMENTED** | `golden/results_sample/pk_analyses.csv` |
| Parameter identification | `run_pi.R` task `parameter_identification` | PI spec + `.pkml` → `pi_result.json` | `ospsuite.parameteridentification` 2.2.0 — BOBYQA, HJKB, DEoptim | **IMPLEMENTED** | `pi_smoke.R`, `pi_relative_group.R` (known-truth) |
| Population generation and simulation | `run_job.R:215-285` task `population` | demographics or `population.csv` → per-individual outputs, `vpc.json`, `occasion.json` | `createPopulationCharacteristics` / `createPopulation` | **IMPLEMENTED** | `golden_tasks.R:62-104` (6 individuals; two occasion seeds differ; same seed reproduces) |
| Local sensitivity analysis | `run_job.R:286-301` task `sensitivity` | parameter paths, steps, variation range → `sensitivity.csv` | `SensitivityAnalysis` + `runSensitivityAnalysis` | **IMPLEMENTED** | golden `tasks` |
| Simulation batch (uncertainty sampling) | `run_job.R:302-343` task `batch` | parameter value sets → per-run results | `createSimulationBatch` / `runSimulationBatches`, values converted to base units | **IMPLEMENTED** | golden `tasks`; three logP values give distinct peaks |
| Parameter read-back | `run_job.R:152-169` | paths + units → `parameters.json` | `getParameter(stopIfNotFound=FALSE)` + `toUnit` | **IMPLEMENTED** | committed real output, 2026-12-08 |

### 7.2 Implemented independently by the product

| Capability | Location | Method | Status | Notes and limits |
|---|---|---|---|---|
| **Non-compartmental analysis** | `pbpk_domain/nca.py` (156 l) | Cmax, tmax, AUC to last (linear-up/log-down **or** plain linear), terminal λz by best adjusted R² or a fixed number of last points, AUC∞ | **IMPLEMENTED** | Fewer than two points raises. Used for both observed and simulated profiles so the comparison is like-for-like |
| **Goodness-of-fit metrics** | `pbpk_domain/metrics.py` (76 l) | fold errors, **GMFE** = 10^mean(\|log10(pred/obs)\|), fraction within fold, Guest limits | **IMPLEMENTED** | Invalid pairs are excluded **and counted**, never dropped silently. **AFE and AAFE are NOT FOUND anywhere in the repository** — GMFE is the fold-error summary used throughout |
| **Prediction error** | `pbpk_domain/acceptance.py` | `(pred − obs)/obs × 100` | **IMPLEMENTED** | The owner's 2026-12-11 standard applies \|PE\| < 10 % **strictly** (9.9 % passes, 10.0 % fails) to AUC and Cmax of every comparison |
| **Acceptance evaluation** | `pbpk_domain/acceptance.py` (202 l, locked) | fold limits per ICH M15 risk tier; Guest δ=2 for DDI ratios; groups by (role, analyte, group, quantity); an empty group set **fails** | **IMPLEMENTED** | §15.3 |
| **Round evaluation** | `pbpk_domain/campaign/evaluate.py` (286 l) | prediction read **at the observed sampling times**, else cut to [t_first, t_last], then NCA; AUC + Cmax comparisons; IV shape evidence (early geometric-mean ratio ≤2×tmax, Vss from MRT/AUC moments) | **IMPLEMENTED** | `[DOC≠CODE]` the docstring calls the predicted AUC "trapezoidal … matching the engine's `AUC_tEnd`", but the call uses the default linear-up/log-down rule; the two differ on a declining phase |
| **Diagnostics** | `pbpk_domain/diagnostics.py` (286 l, locked) + `diag_rules.yaml` | ~16 evidence labels from PK residuals, fit signals and fed signals → cause → ordered permitted actions | **IMPLEMENTED** | §12.5. Five of 20 rules can never fire (§25.2) |
| **Visual predictive check** | `pbpk_domain/campaign/vpc.py` | 100 virtual individuals; gate requires ≥ 80 % of observed points inside the 5–95 % band; LLOQ points not counted | **IMPLEMENTED** | Gates S1 and S2 only; **reported** at S4 (corrected after a known-truth run escalated at S4 on a VPC of 70 %) |
| **Uncertainty propagation** | `pbpk_domain/campaign/prediction.py` (142 l) | 200 samples, ±10 %, log-normal or normal draws **truncated by resampling, never clipped** → 5/50/95 % AUC and Cmax intervals | **IMPLEMENTED** | **Correlations between parameters are explicitly not propagated** |
| **Identifiability (before a fit)** | `pbpk_domain/campaign/identifiability.py` | splits candidates by minimum sensitivity; of a pair with \|r\| > 0.95 keeps the more sensitive; a candidate with no sensitivity row is an **error**, not a silent omission; profile-likelihood flatness test | **IMPLEMENTED** in the domain; **the orchestrator activity that would run it inside the loop is unwired** |
| **Identifiability (after a fit)** | `pbpk_domain/identifiability.py` (92 l) | MS-01's `fix_and_refit`: fix the member with the more reliable source **at its signed-MAP source value** (evidence grade A–D first, then FIXED beats PREDICTED), refit the rest; refuses a unit mismatch | **IMPLEMENTED** | If neither can be chosen it returns a reason and the round escalates |
| **Fit assessment** | `pbpk_domain/fitting.py` (242 l) | findings `NO_CONVERGENCE`, `MULTIPLE_OPTIMA` (<50 % start agreement), `AT_BOUND` (within 1 % normalised), `HIGHLY_CORRELATED` (\|r\|>0.95, strongest first), `POORLY_DETERMINED` (CI width > \|estimate\|) | **IMPLEMENTED** | Also Latin-hypercube start sampling and multistart planning (4–32 starts) |
| **Bioequivalence statistics** | `pbpk_domain/bioequivalence.py` (169 l) | paired log-difference average BE for a virtual crossover; GMR with CI; `parallel_be`; `be_zone`; probability of success | **IMPLEMENTED** | `STANDARD_LIMITS = (0.80, 1.25)`. **Replicate designs are absent** |
| **Virtual bioequivalence trials** | `pbpk_domain/vbe.py` (144 l) + `orchestrator/vbe_activities.py` | both arms on the same individuals on separately seeded occasions; K trials × n subjects; GMR CI per trial; PoS per metric and jointly; validation gate against an observed BE study | **IMPLEMENTED (illustrative)** | `VBE_METRICS = ("AUC_inf","C_max")` (PK-Sim's own names). Never defaults: a missing input yields `status: NOT_RUN` with a reason |
| **Dissolution and f2** | `pbpk_domain/dissolution.py` (291 l) | canonical profiles; plausibility checks; f2 computed **only** when the ruleset's conditions hold, otherwise the reason is reported; Weibull release fit in PK-Sim's own parameterisation | **IMPLEMENTED**, equation engine-confirmed | `ENGINE_CONFIRMED = True` with a citable provenance string: engine-image run 37919482630, 2026-10-09, within 1 % of dose, scripts `golden/weibull_check.R` + `compare_weibull.py` |
| **Static DDI screening** | `pbpk_domain/ddi_static.py` (120 l) | ICH M12 basic models R1, R1,gut, R2, R3 and mechanistic-static AUCR | **IMPLEMENTED but gated OFF** | `screen()` raises `RulesetNotApprovedError` because `ddi_static_screening.yaml` is `UNVERIFIED`, unless the caller explicitly opts into exploratory use |
| **Figure digitisation** | `pbpk_domain/digitize.py` (78 l) | human-marked axis calibration (linear or log) → data units; the overlay is approved before use | **IMPLEMENTED** | Nothing is auto-detected; resolution in data units per pixel is reported as the digitisation uncertainty |
| **Reproducibility verification** | `pbpk_domain/reproducibility.py` (209 l, locked) | byte-exact for deterministic files; for `numeric` tables it **parses the CSV and compares cell by cell** at 1e-6; emits a real `rerun_all.R` | **IMPLEMENTED** | "The comparison never trusts a hash alone for a numeric table" |
| **Exposure–response / PD** | — | — | **NOT FOUND** | Refused at the feasibility gate (§6.6) |

### 7.3 What is conspicuously absent

| Expected capability | Status | Note |
|---|---|---|
| Population PK (NLME estimation) | **NOT FOUND** | The product does population *simulation*, never population *estimation*; no NONMEM/Monolix/nlmixr path exists |
| AFE / AAFE | **NOT FOUND** | GMFE only |
| Profile-likelihood or bootstrap confidence intervals | **NOT FOUND** | `run_pi.R:268-270` actively refuses any `ciMethod` other than the Hessian on the transformed path. `[DOC≠CODE]` `ARCHITECTURE_PACK.md:158` lists all three as available — true of the *package*, misleading about the *product* |
| Global (variance-based) sensitivity analysis | **NOT FOUND** | Local sensitivity only |
| Parameter correlation propagated into prediction intervals | **NOT FOUND** | `prediction.py` states the omission explicitly |
| Results → Parquet ingestion, PK parameters into Postgres | **PLANNED, self-declared** | `orchestrator/activities.py:26-31`: "Phase 0 target … Until then only the manifest is acknowledged" — the body only logs |

---

## 8. Parameter identification and fitting architecture

This is the most consequential subsystem for a next-generation calibration layer, and the part that goes furthest
beyond wrapping the engine.

### 8.1 The fitting sequence, as implemented

```mermaid
sequenceDiagram
  autonumber
  participant ST as _run_stage<br/>local_runner.py:620
  participant RD as _run_round<br/>local_runner.py:1002
  participant BS as build_round_snapshot<br/>campaign_activities.py:428
  participant BF as _build_fit_request<br/>campaign_activities.py:297
  participant FS as build_fit_spec<br/>pbpk_domain/fit_spec.py:217
  participant MS as plan_multistart + plan_jobs<br/>fitting.py / fitting_activities.py
  participant E as engine (N parallel subprocesses)
  participant AS as assess_fit_round<br/>fitting.py:193
  participant AP as _apply_round_fit<br/>campaign_activities.py:686
  participant EV as evaluate_round + diagnose_round + choose_action

  ST->>RD: RoundContext(stage, round_index, cpf_uri, pending_action, deadline_seconds, …)
  RD->>BS: build the round's snapshot from the CPF and the signed MAP's scenarios
  BS->>BS: needs_fit = pending_action's verb in ("fit","fix_and_refit")
  BS->>BF: (only when needs_fit)
  BF->>BF: _stage_fits — replay the stage's actions; a fix_and_refit<br/>fixes the more reliable member at its SIGNED source value
  BF->>BF: resolve_fit_ids — expand {enzyme}/{name} templates against the CPF,<br/>split a joint target "a+b+c", qualify "<compound>::<id>" in a model system
  BF->>BF: for each GATED scenario of this stage with an observed profile:<br/>FitSimulation(study_id, pkml name, output_path, observed, protocol, formulation)
  Note over BF: declares "Concentration (molar)" where needed, "or ospsuite<br/>reads µmol/l as a mass concentration and the fit is meaningless"
  BF->>FS: build_fit_spec(cpf, fit_ids, simulations, bounds_override, seed,<br/>equal_study_weights = (stage == "SJ"), system)
  FS->>FS: bounds = override → fit_policy (MAP-signed) → plausibility → FitSpecError<br/>start = current value clamped; a DERIVED record emits NO start key<br/>group factor bounds narrowed so no member leaves its signed bounds
  FS-->>BF: PI spec {algorithm, max_evaluations, seed, simulations[], parameters[], groups[], output_mappings[]}
  BF->>BF: write the spec atomically, sha256 it
  BF-->>RD: FitRoundRequest{base_spec_uri, parameters[bounds], simulations_per_evaluation,<br/>seconds_per_simulation, cores, budget_seconds, seed}
  RD->>E: simulate the PRE-fit CPF (export_pkml=true)
  E-->>RD: manifest with one .pkml per simulation
  RD->>RD: collect_pkml_inputs — the fit's model inputs
  RD->>MS: plan_jobs(fit_request)
  MS->>MS: plan_multistart — 4..32 starts sized to the budget;<br/>BudgetTooSmallError if even 4 will not fit
  MS->>MS: sample_start_values — Latin hypercube within the bounds, seed + index
  MS-->>E: N parameter_identification jobs (ONE START EACH)
  par N starts in a ThreadPoolExecutor
    E->>E: run_pi.R — BOBYQA/HJKB/DEoptim on the free vector
    E->>E: Hessian CI, correlation matrix, re-key PK-Sim names → CPF ids
  end
  E-->>AS: N × pi_result.json
  AS->>AS: pick the best objective; findings NO_CONVERGENCE · MULTIPLE_OPTIMA (<50 % agree) ·<br/>AT_BOUND (within 1 %) · HIGHLY_CORRELATED (|r|>0.95) · POORLY_DETERMINED (CI > |estimate|)
  AS-->>RD: FitRoundOutcome{starts[], acceptable, at_bound[], correlated_pairs[], starts_agreement, correlations[], ci_error}
  RD->>AP: apply the best start's estimates
  AP-->>RD: NEW CPF VERSION — status FITTED, ParameterIdentification provenance,<br/>Uncertainty{sd, cv_percent, ci95_lower, ci95_upper, method:"hessian"}
  RD->>RD: RE-SIMULATE the fitted CPF (phase "postfit") so the fit is judged<br/>in the round it happened, carrying fit_signals into the diagnosis
  RD->>EV: evaluate_round(judged_ctx, run_result)
  EV-->>ST: gate passed → stage PASSED · else diagnose → choose_action → next round
```

### 8.2 Parameter selection — three filters, in order

A parameter can be fitted only if it survives all three:

1. **MS-01's stage plan.** `STAGE_PLAN[stage]["fit_candidates"]` (`campaign/map.py:45-82`) — a fixed, templated list
   per stage, signed into the MAP. S1: hepatic CLspec / kcat / total plasma clearance, transporter kcat, logP, renal
   GFR fraction, renal TS CLspec, cellular permeability, fu. S2: intestinal permeability, reference solubility, EHC
   fraction, hepatic Km and Vmax, transporter kcat (**plus** the S1 clearance set only where the plan allows it — a
   person's switch with a reason, on by default when no study trains S1). S3: Weibull t50 and shape, fed solubility
   factor. SM: the metabolite-qualified equivalents plus `formation`. SJ: whatever S1–S3 and SM fitted. S0, S4–S7:
   **nothing**.
2. **The diagnostics ruleset.** Only an action the round's evidence maps to is permitted (§12.5).
3. **The CPF's own fit policy.** `_fittable_candidates` (`campaign_activities.py:886-920`) drops any candidate the
   CPF cannot fit — no fit bounds, no such parameter, or no engine path — and the round's notes name exactly what was
   dropped and why: *"not fittable in this CPF: …: no fit bounds, or no such parameter or engine path"*.

### 8.3 Bounds, starts, transformations, constraints

| Concern | Implementation |
|---|---|
| **Bounds precedence** | strategist override → **`fit_policy`** (the bounds the MAP signed) → **`plausibility`** → `FitSpecError`. `pbpk_domain/fit_spec.py:166-177` |
| **Plausibility is a hard ceiling** | `ParameterRecord._consistency` refuses a CPF whose fit-policy bounds lie outside its plausibility range (`cpf/models.py:168-173`) |
| **Start value** | the current value clamped into the bounds. A **DERIVED** record with no value of ours emits **no `start` key at all**, so PK-Sim's own calculated value for that very simulation is used, and a multistart draws within the bounds as usual |
| **Transformation** | per-parameter `scale: "linear" | "log"` from the signed fit policy. A log scale means the engine optimises log(value) and takes the CI on that scale. A log-scaled fit with a non-positive lower bound raises |
| **Dimensionless parameters** | carry **no `unit` key** — "a JSON null does not survive `run_job.R`'s re-serialisation (R writes it back as `{}`), and ospsuite then rejects the empty unit" |
| **Fixed vs estimated** | `ParameterStatus` FIXED is never fitted; PREDICTED may be if a policy allows; MISSING blocks S0. D-37: every MS-01 candidate a person neither estimates nor holds fixed is fitted when the diagnosis names it |
| **Shared vs simulation-specific** | a CPF parameter is **one value for the whole compound**, shared across every simulation in the spec (`paths[{simulation, path}]` lists them all). Simulation-specific values exist only through `EngineBinding.route` (oral vs iv) and formulation alternatives |
| **Parameter groups ("Use as Factor")** | `FitGroup` (`cpf/models.py:64-88`): ≥2 members, one dimensionless factor *f* optimised in their place, each member simulated at *f* × its current value so the split between them is kept. Factor bounds must satisfy `0 < lower ≤ 1 ≤ upper`; `reason` and `split_source` are **both required, min length 1**; the group is chosen by a person and signed with the MAP. `_fit_groups` narrows the factor's bounds so no member can leave its own signed bounds |
| **Cross-compound targets** | `<compound>::<id>` resolves to that compound's CPF inside a model system; the estimate returns to the compound it names |

### 8.4 The optimiser layer — `run_pi.R` (432 lines)

- **Algorithms:** exactly three, all from the OSP package — **BOBYQA** (`maxeval`), **HJKB** (Hooke–Jeeves with
  bounds, `maxfeval`), **DEoptim** (differential evolution, `itermax`, `NP`). Anything else stops. Default BOBYQA with
  `max_evaluations = 200`.
- **One job = one start.** Multi-start is a *platform* concern: `plan_jobs` fans out N jobs with
  `options.start_index`, `options.start_values` and `seed = request.seed + index`.
- **Objective and residuals** are the package's: residuals × weight, squared and summed. The product contributes the
  **per-dataset weight** — `w = sqrt(N/(k·n))` for N points across k studies, so each study contributes N/k and the
  mean squared weight stays 1, leaving the objective's scale unchanged (MS-01 v1.1 SJ, D-04, UNVERIFIED). Applied
  **only at stage SJ**; every other stage weighs each *point* equally. Golden-verified on a real engine: weight 2 ⇒
  objective ×4 with the optimum unmoved.
- **Observed data** becomes an ospsuite `DataSet` with `yErrorType ∈ {ArithmeticStdDev, GeometricStdDev}` (anything
  else stops), LLOQ, molecular weight and a molar-or-mass dimension.
- **The base-unit trap, documented with its date.** `run_pi.R:301-306`: *"in PI 2.2.0 the optimiser applies values in
  the base unit whatever `PIParameters$unit` says … (verified on the engine 2026-09-24: a permeability fitted 'in
  cm/min' was really fitted in dm/min, and stored 10× too low)."* Bounds are therefore converted with `toBaseUnit`,
  and set in a deliberate widen → set-start → narrow order because "the setters reject a bound on the wrong side of
  the start".
- **Log scale and relative groups are a custom optimiser wrapper.** `TransformedParameterIdentification`
  (`run_pi.R:241-290`) is an R6 subclass that **overrides the package's non-exported `.runAlgorithm` and
  `estimateCI`**, driving the optimiser over a "free vector" (one entry per group factor plus one per ungrouped
  parameter, each on its own scale) while leaving residuals, weights, LLOQ handling and the algorithms to the
  package. The authors label the risk themselves (`:235-238`): *"uses the package's internal `Optimizer`, `PIResult`
  and simulation-state helpers, which are not exported: pinned to ospsuite.parameteridentification 2.2.0, and
  `golden/pi_relative_group.R` fails if they change."* When neither groups nor a log scale are present the package's
  own class is used unchanged, and the golden test asserts **bit-level equivalence** of that path.
- **Validation refuses rather than guesses**: duplicate group, group/parameter name clash, a parameter naming an
  undefined group, an empty group, a start outside its bounds, a non-positive group minimum, a non-positive log
  minimum, and — importantly — that `f_lo × member_start` and `f_hi × member_start` stay inside each member's own
  bounds.
- **Convergence is not computed by the product**: `convergence`, `algorithm`, `objective_value` and
  `function_evaluations` are taken verbatim from `PIResult$toList()`; acceptance is judged afterwards by
  `pbpk_domain.fitting.assess_fit`.
- **Confidence intervals: Hessian only.** σ² = SSR/(n−p). A log entry reports `exp()` bounds (asymmetric, strictly
  positive), log-normal CV, and `sd = cv × estimate`. **No CI is interpreted scientifically, not swallowed**
  (`:420-422`): *"no CI (and so no correlations) when the covariance matrix is not positive definite: itself a sign
  the fitted parameters cannot all be identified from these data"* → `ci_error`.
- **Correlations** are flattened from the package's matrix into `[{a,b,r}]` keyed by **CPF ids**, or by group name in
  place of its members.
- **Traceability:** estimates are re-keyed from PK-Sim parameter names to CPF ids **by full path**, keeping the
  PK-Sim name alongside, and every value is scaled back into the CPF's unit; the exact spec that ran is exported with
  the results "so a reviewer can re-run exactly this start".

### 8.5 Sanitized representative PI spec (the structure `run_pi.R` reads)

```json
{
  "algorithm": "BOBYQA",
  "max_evaluations": 200,
  "seed": 1,
  "simulations": [
    {"id": "STUDY-IV-001", "pkml": "snapshot-STUDY-IV-001.pkml"},
    {"id": "STUDY-PO-002", "pkml": "snapshot-STUDY-PO-002.pkml"}
  ],
  "parameters": [
    {
      "name": "elim.hepatic.CYP3A4.clspec",
      "min": 0.0001, "max": 100.0, "start": 0.8,
      "unit": "l/µmol/min",
      "scale": "log",
      "paths": [
        {"simulation": "STUDY-IV-001", "path": "Example-A-CYP3A4-Optimized|CLspec/[Enzyme]"},
        {"simulation": "STUDY-PO-002", "path": "Example-A-CYP3A4-Optimized|CLspec/[Enzyme]"}
      ]
    },
    {
      "name": "perm.intestinal",
      "min": 1e-08, "max": 0.001,
      "unit": "cm/min",
      "paths": [{"simulation": "STUDY-PO-002", "path": "Example-A|Specific intestinal permeability (transcellular)"}]
    }
  ],
  "output_mappings": [
    {
      "simulation": "STUDY-IV-001",
      "output_path": "Organism|PeripheralVenousBlood|Example-A|Plasma (Peripheral Venous Blood)",
      "scaling": "log",
      "observed": {
        "name": "STUDY-IV-001",
        "times": [5, 15, 30, 60, 120, 240, 480],
        "values": [1.82, 1.41, 1.09, 0.72, 0.41, 0.14, 0.03],
        "time_unit": "min", "unit": "µmol/l",
        "dimension": "Concentration (molar)",
        "mol_weight": 408.5,
        "lloq": 0.01
      }
    }
  ]
}
```

*Note the two deliberate omissions in the second parameter: no `start` (a DERIVED value PK-Sim calculates) and no
`scale` (linear). A dimensionless parameter would also carry no `unit` key.* A `groups` array appears only when a fit
group is in play, each entry `{name, members[], min, max, start: 1.0, scale}`.

### 8.6 Can PI tasks be generated dynamically, and can they span simulations?

| Question | Answer |
|---|---|
| Generated dynamically? | **Yes, within a fixed vocabulary.** Every PI spec is assembled at run time from the round's chosen action, the current CPF and the MAP's scenarios. What cannot be generated is a *target outside* `STAGE_PLAN` ∩ the diagnostics ruleset ∩ the CPF's fit policy |
| Span multiple simulations? | **Yes.** `simulations_per_evaluation = len(simulations)`; one spec carries every gated scenario of the stage that has an observed profile, and a compound-level parameter lists one path per simulation, so the same value is identified jointly from all of them |
| Shared parameter constraints maintained? | **Yes, by construction** — there is only one value per CPF parameter. Fit groups add a second kind of shared constraint (one factor across several parameters, splits preserved) |
| Sequential fitting? | **Yes** — that is what the stage sequence is: S1 fits disposition from IV data, S2 absorption from oral data without re-fitting S1's clearance (unless the plan allows it), S3 the formulation, SM the metabolites, then SJ refines jointly |
| Simultaneous multi-study fitting? | **Yes**, within a stage; and SJ fits over every internal study at once with equal study weights |

### 8.7 How a fit result is committed, and whether it propagates

`_apply_round_fit` (`campaign_activities.py:686-740`) → `run_round` (`:742-766`) produces a **new CPF version** in
which each estimated parameter becomes `FITTED` with `ParameterIdentification` provenance recording the version it
superseded, plus its `Uncertainty` (sd, CV %, 95 % CI, method `hessian`).

**There is no per-simulation model file to update, and therefore nothing can go stale.** Every simulation is
regenerated from the CPF by `build_round_snapshot` on every round, so a fitted value propagates to every dependent
simulation **by construction**. This is the single most valuable architectural property in the system for a
next-generation layer: the CPF is the system of record and the model is a pure function of it.

Two mechanisms protect that guarantee across stages:
- **The no-regression gate** (`local_runner.py:537-556`, `_no_regression:840-864`): when a fit stage changes the CPF,
  every earlier stage that passed is judged again on the new values. The remedy tried first is one joint fit (SJ) over
  the stages up to this one; if that does not pass, the stage is `ESCALATED` with reason `regression`.
- **The change ledger**: `CampaignArtifactWriter.record_change` records every parameter change with the round and
  action that caused it, and the verdicts it moved — surfaced on the monitor and in the MAR.

---

## 9. Scientific data dictionary

### 9.1 The CPF — Compound Parameter Framework (the system of record)

`packages/pbpk-domain/src/pbpk_domain/cpf/models.py` (263 lines, **locked**). Every model is pydantic
`frozen=True, extra="forbid"`.

```
CPF
├─ compound: str                      min length 1
├─ version: int ≥ 1                   consecutive; CPF.replace() is the only versioning path (version + 1)
├─ parameters: tuple[ParameterRecord] unique ids enforced
├─ created_at: datetime (UTC)
├─ note: str | None
└─ fit_groups: tuple[FitGroup]        chosen by a person, signed with the MAP
```

| `ParameterRecord` field | Type | Meaning / rules |
|---|---|---|
| `id` | str, min 1 | the CPF parameter id (token grammar below) |
| `value` | float \| str \| None | numeric for quantities, a **string for categorical** parameters (calculation methods, a binding partner) |
| `unit` | str \| None | **the unit PK-Sim stores this in**; `None` = dimensionless or categorical |
| `status` | enum | `FIXED` measured/known, never fitted · `FITTED` identified by PI · `DERIVED` computed by PK-Sim · `PREDICTED` in-silico, may be fitted if a policy allows · `MISSING` blocks S0 |
| `fitted_at_stage` | str \| None | which stage produced the value |
| `fit_policy` | `FitPolicy` \| None | `stage: tuple[str,…]`, `lower`, `upper`, `scale: linear\|log`. Validators: `lower < upper`; a log scale needs `lower > 0` |
| `plausibility` | `Plausibility` \| None | `lower`, `upper`, `source` — **a hard ceiling fitting may never exceed** |
| `provenance` | `Provenance` \| None | `source_type`, `reference`, `run`, `supersedes`, `method` (PK-Sim `ValueOrigin.Method`, harvested values only), `evidence` (the accepted evidence item id@version) |
| `engine_binding` | `EngineBinding` \| None | `building_block` (Compound/Individual/Formulation/Protocol/Simulation/ExpressionProfile), `parameter` (the engine parameter name, or a full path for Individual/Simulation), `process` (`"InternalName:Molecule"`), `data_source`, `route` (`oral\|iv`, limits a Simulation binding to simulations dosed that way) |
| `uncertainty` | `Uncertainty` \| None | `sd`, `cv_percent`, `ci95_lower`, `ci95_upper`, `method` (default `"hessian"`) — set when the value was fitted |

**Invariants that matter** (`_consistency`, `models.py:159-174`): a `MISSING` parameter must carry **no** value;
every other status **must** carry one **except `DERIVED`**, which may leave it to PK-Sim (owner decision 2026-12-06 —
"a permeability the client does not give is PK-Sim's calculated one"); and fit-policy bounds must lie **inside** the
plausibility range.

**`FitGroup`**: `name` (pattern-constrained), `members` (≥ 2, no duplicates, none in two groups, all present in the
CPF), `lower`/`upper` with `0 < lower ≤ 1 ≤ upper`, `scale` (default `log`), and **`reason` and `split_source` both
required with min length 1** — the platform refuses an unexplained group.

### 9.2 The parameter id token grammar

There is **no parser and no regex**. The grammar is the 51 prefix/suffix rules in
`packages/pbpk-domain/src/pbpk_domain/parameters/registry.yaml` (locked, `version "1.3"`, `status UNVERIFIED`) plus
segment conventions each consumer applies.

| Pattern | Meaning |
|---|---|
| `phys.mw`, `phys.logp`, `phys.solubility.ref`, `phys.solubility.ref_ph`, `phys.solubility.table` | compound physicochemistry |
| `phys.pka.{acid\|base}.{i}`, `phys.pka.neutral` | pKa list |
| `phys.halogens.{F\|Cl\|Br\|I}` | halogen counts |
| `bind.fu`, `bind.partner`, `bind.specific.{partner}.{koff\|kd}` | plasma and specific binding |
| `perm.cellular`, `perm.intestinal` | permeability |
| `dist.partition_method`, `dist.permeability_method` | PK-Sim calculation methods (categorical; compared as *branches*, never fitted) |
| `elim.hepatic.{enzyme}.{clspec\|km\|vmax\|kcat\|cl_intrinsic}` | a hepatic pathway on one enzyme |
| `elim.hepatic.total.plasma_clearance` (alias `elim.hepatic.total_cl`) | PK-Sim `LiverClearance` |
| `elim.renal.gfr_fraction`, `elim.renal.ts_clspec`, `elim.renal.total.plasma_clearance` | renal |
| `elim.ehc_fraction` | enterohepatic recycling, set on the Individual at `Organism\|Liver\|EHC continuous fraction` |
| `elim.fe_urine`, `elim.fm.{enzyme}` | clinical fractions — **kept for checks, never placed in the model** |
| `transp.{name}.{km\|vmax\|kcat\|clspec}` | active transport |
| `ddi.perp.{molecule}.{ki\|ec50\|emax\|kinact}` | perpetrator parameters |
| `form.{name}.type`, `form.{name}.weibull.{t50\|shape\|lag\|suspension}`, `form.{name}.particles.{radius\|thickness\|distribution}`, `form.{name}.bins` | formulations |
| `food.fed_solubility_factor` | the fed-state factor (**an S3 candidate with no engine binding yet**) |
| `expr.*` / `indiv.*` / `sim.*` / `sim[oral]…` / `sim[iv]…` | expression, individual physiology and simulation-level overrides (route-scoped) |
| `cmpd.<harvested PK-Sim name>` | any other compound parameter, by its harvested engine name |
| `<id>@<alternative>` | one alternative of a compound property group |
| `<compound>::<id>` | another compound's parameter inside a model-system fit |
| `pd.*` | **reserved for MoBi module parameters; out of scope for MS-01 v1.0 and absent from the code** |

Resolution example — `elim.hepatic.{enzyme}.clspec`: family `elim.hepatic` (registry `placement: process`,
`builder_process: true`) → the molecule token is taken by `rpartition(".")` → the suffix `clspec` is looked up in the
harvested `PROCESS_PARAMETERS` table, which yields **two** candidate PK-Sim process types
(`MetabolizationSpecific_FirstOrder` and `rCYP450_FirstOrder`, both carrying `CLspec/[Enzyme]`). The module
**deliberately refuses to choose** and returns a list — a person or the harvested data decides.

**Registry fields per rule:** `key` (an exact id, or a family ending `.` or `[`), `suffix`, `placement`
(`model` the builder sets it / `reference` kept for checks / `process`), `builder_process`, `storage` (unit family,
`fraction`, `dimensionless` or `not_converted` with its reason), `pksim_compound` / `pksim_individual`,
`builder_unit`, `physical_bounds` (outside → flagged for review, never refused), `origin`
(`in_vivo|in_vitro` → PK-Sim `ValueOrigin.Method`), `alias_of`, `refused` (with the reason), `drift`.

**The vocabulary is pinned by a characterization test.** `docs/architecture/parameter-vocabulary.json` (70 KB)
records, for **104 parameter ids**, eleven answers each — placement, storage family, bounds, ValueOrigin method, S0
satisfaction, binding candidates, compound path, and the *exact* conversion-error strings — plus 24 code tables.
`tests/architecture/test_parameter_characterization.py` fails on any difference; a science change rewrites the
snapshot deliberately with the owner's approval.

**`[DOC≠CODE]`** `packages/pbpk-domain/schemas/cpf.schema.json` — the published JSON Schema an external consumer
would validate against — **is stale and unguarded**. Regenerating `CPF.model_json_schema()` and comparing shows it is
missing the entire `FitGroup` definition, `CPF.fit_groups` and `Provenance.evidence` (verified during this
inspection: its `$defs` are `EngineBinding, FitPolicy, ParameterRecord, ParameterStatus, Plausibility, Provenance,
Scale, Uncertainty` and its `CPF` properties are `compound, version, parameters, created_at, note`). No test, script
or CI job references it, and it is **not** in `locked-files.json`. A consumer validating a current CPF against it
would reject a valid document.

### 9.3 The study record — what a clinical study is to this product

`packages/pbpk-domain/src/pbpk_domain/campaign/split.py:183-240` (locked), "a clinical study as it arrives from
intake (MS-01 §3.1), reduced to the fields the split needs".

| Group | Fields |
|---|---|
| Identity | `study_id` (min 1), `reference` |
| Population | `species` (default `"Human"`), `population_type` (`healthy`\|`patient`), `special_population` (`pediatric`\|`hepatic_impairment`\|`renal_impairment`\|`pregnancy`\|`elderly`\|None), `n` (> 0) |
| Design | `design` (`SD`\|`MD`), `dosing_interval_h`, `n_doses`, `dose_phases` (a regimen whose doses differ — loading then maintenance; validated to be in time order, to match `dose_mg` as its first dose, and to be an MD study), `crossover` |
| Dose and route | `route` (`iv_bolus`\|`iv_infusion`\|`oral`\|`other`), `dose_mg` (> 0), `dose_per_kg`, `infusion_time_min` (**required for an IV infusion; absent means a bolus**) |
| Product | `formulation` (`solution`\|`suspension`\|`ir_tablet`\|`ir_capsule`\|`mr`\|`other`), `formulation_name` (the CPF formulation a solid oral study used) |
| Food | `food_state` (`fasted`\|`fed`), `meal_type`, `meals` (every meal as given: hours after the first dose — negative means before it — the PK-Sim meal template, its name as published, and any changed values) |
| Simulation fidelity | `inactive_processes` (process selections the study's simulation leaves out — e.g. a CYP2C19 poor-metaboliser phenotype), `default_simulation_values` (simulation-level values left at PK-Sim's default), `water_ml_per_kg` (the water drunk with an oral dose; None = PK-Sim's 3.5 ml/kg), `solver` (settings the published simulation sets) |
| Individual | `demographics` (`Demographics`, below), `published_individual` (a reference model's own physiology, expression **and seed**) |
| Observations | `statistic` (`individual`\|`mean_sd`\|`mean`), `n_timepoints` (> 0), `lloq`, `matrices` (default `{"plasma"}`) |
| Context | `co_medication`, `genotype`, `multiple_dose_levels` |
| Model system | `analyte` (what the study measures), `product` (what it administers) |

`Demographics`: `population` (default `European_ICRP_2002`), `sex`, `age_years`, `age_min`/`age_max` (the study's
reported range, used for its VPC population), `weight_kg`, `height_cm` (study means written into the individual's
`OriginData`, from keys harvested from the OSP Midazolam model's Korean individual), `proportion_of_females`
(0–100; the population's mix, deliberately **not derived from `sex`** — "the individual is one sex, the population
the study's mix", owner decision 2026-12-09, UNVERIFIED), and `sex_reason` (why the individual is that sex).

### 9.4 Study classification and the data split — deterministic

`classify(study)` assigns **exactly one** of 11 classes (`split.py:274-301`). Flagged conditions take precedence
"because MS-01 never fits such studies in S1–S3":

```
species != Human            → PRECLINICAL
special population/patient  → SPECIAL
genotype                    → PGX
co-medication               → DDI
  then, for healthy adults:
IV and single dose          → IV_SD
oral + fed                  → PO_FED
oral + multiple dose        → PO_MD
oral + modified release     → PO_MR
oral fasted SD + solution   → PO_SOL_FASTED
oral fasted SD + IR solid   → PO_IR_FASTED
anything else               → PO_OTHER
```

`information_score(study) = n × n_timepoints × weight`, where weight comes from the statistic (individual >
mean_sd > mean) plus **0.3 for urine/faeces data** and **0.3 for a study spanning several dose levels**.

`split_studies(...)` assigns each study `INTERNAL` (fitted), `EXTERNAL` (held out for validation) or `SUPPORTIVE`
(context only), **and records a sentence for every decision and every limitation**. The split is frozen into the MAP
before any fitting. Rule 4: a flagged class with a *planned application* becomes EXTERNAL validation for that
application at S6; without one it is SUPPORTIVE.

### 9.5 Evidence, provenance and value kinds — IMPLEMENTED

The platform distinguishes measured, literature, assumed, predicted, default and uncertain values along **four
independent axes**:

| Axis | Where | Values |
|---|---|---|
| **Parameter status** | `ParameterStatus` | FIXED · FITTED · DERIVED · PREDICTED · MISSING |
| **Evidence grade A–D** | `modeler_project/evidence_grading.yaml` (v0.1, UNVERIFIED, **not locked**) | D assumption · C prediction, or a source that itself calls the value predicted, or indirect (read from a figure / computed) · B animal, or a human *in vitro* system where a human *in vivo* value can exist, or incomplete, or secondary (a database, the OSP library, the proposal) · A a primary report, complete and quoted. **"A prediction never outgrades a measurement"** |
| **PK-Sim `ValueOrigin`** | `snapshot/models.py` | `Source ∈ {ParameterIdentification, Unknown, Publication, Database, Other}` and `Method ∈ {InVitro, InVivo, Assumption, ParameterIdentification, Other, Unknown}` — both constrained to harvested enums, with the exact human label preserved in the description |
| **Data origin (real vs not)** | `pbpk_domain/data_origin.py` | `REAL_ORIGINS = {CLIENT, LITERATURE, FIGURE_DIGITIZED, OSP_LIBRARY}`; `SYNTHETIC` and `ILLUSTRATIVE` can run the pipeline but a verdict judged on them is **"TEST ONLY: no real observed data"** and cannot be signed outside an exploratory project. **An unrecorded origin is not treated as real** |

Three further provenance mechanisms: a **slot state** per PK-Sim input (`matched` / `assumed` / `empty` /
`to_be_fitted` / PK-Sim default), an **engine read-back** store recording the values PK-Sim itself calculated in a
given round, and `source_selection.yaml` (D-32, v0.1, UNVERIFIED): within 10 % keep one value with all its sources;
within 2-fold keep the best source; beyond that a person chooses; **never averaged**.

### 9.6 Representative sanitized CPF (abridged)

```json
{
  "compound": "Example-A",
  "version": 3,
  "created_at": "2026-12-09T18:02:11Z",
  "note": "S2 fit of intestinal permeability applied",
  "parameters": [
    {"id": "phys.mw", "value": 408.5, "unit": "g/mol", "status": "FIXED",
     "provenance": {"source_type": "Publication", "reference": "drug substance summary p.1 l.6",
                    "method": "InVitro", "evidence": "ev-0012@2"}},
    {"id": "phys.logp", "value": 2.6, "unit": "Log Units", "status": "FIXED",
     "fit_policy": {"stage": ["S1"], "lower": 1.1, "upper": 4.1, "scale": "linear"},
     "plausibility": {"lower": 1.1, "upper": 4.1, "source": "measured logP +/- 1.5 [SME]"},
     "provenance": {"source_type": "Publication", "reference": "…", "method": "InVitro"}},
    {"id": "bind.fu", "value": 0.02, "status": "FIXED",
     "provenance": {"source_type": "Publication", "method": "InVitro"}},
    {"id": "phys.solubility.ref", "value": 0.1, "unit": "mg/ml", "status": "FIXED",
     "provenance": {"source_type": "Publication", "method": "InVitro"}},
    {"id": "phys.solubility.ref_ph", "value": 6.8, "status": "FIXED", "provenance": {"source_type": "Publication"}},
    {"id": "elim.hepatic.CYP3A4.clspec", "value": 0.8, "unit": "l/µmol/min", "status": "FIXED",
     "engine_binding": {"building_block": "Compound", "parameter": "CLspec/[Enzyme]",
                        "process": "MetabolizationSpecific_FirstOrder:CYP3A4", "data_source": "InVitro"},
     "fit_policy": {"stage": ["S1"], "lower": 0.0001, "upper": 100.0, "scale": "log"},
     "plausibility": {"lower": 0.0001, "upper": 100.0, "source": "OSP library range [SME]"}},
    {"id": "perm.intestinal", "value": 6.08e-07, "unit": "cm/min", "status": "FITTED",
     "fitted_at_stage": "S2",
     "fit_policy": {"stage": ["S2"], "lower": 1e-08, "upper": 0.001, "scale": "log"},
     "uncertainty": {"sd": 9.9e-08, "cv_percent": 16.3,
                     "ci95_lower": 4.42e-07, "ci95_upper": 8.37e-07, "method": "hessian"},
     "provenance": {"source_type": "ParameterIdentification", "run": "camp_…-S2-r2",
                    "supersedes": "Example-A@2:perm.intestinal", "method": "ParameterIdentification"}},
    {"id": "elim.renal.gfr_fraction", "value": 4.25, "status": "PREDICTED",
     "engine_binding": {"building_block": "Compound", "parameter": "GFR fraction",
                        "process": "GlomerularFiltration", "data_source": "Literature"},
     "fit_policy": {"stage": ["S1", "S2"], "lower": 0.0, "upper": 6.185, "scale": "linear"},
     "plausibility": {"lower": 0.0, "upper": 6.185,
                      "source": "ceiling 1/(FF x fu) read from the simulated individual [SME, UNVERIFIED]"},
     "provenance": {"source_type": "assumed", "reference": "derived from CLr and fu", "method": "Assumption"}},
    {"id": "form.tablet-T.type", "value": "Weibull", "status": "FIXED", "provenance": {"source_type": "Publication"}},
    {"id": "form.tablet-T.weibull.t50", "value": 3.80, "unit": "min", "status": "FIXED",
     "fit_policy": {"stage": ["S3"], "lower": 1.9, "upper": 7.6, "scale": "log"},
     "plausibility": {"lower": 1.9, "upper": 7.6, "source": "0.5x-2x of the in-vitro fit [SME]"}},
    {"id": "form.tablet-T.weibull.shape", "value": 1.16, "status": "FIXED"}
  ],
  "fit_groups": [
    {"name": "hepatic_pathways", "members": ["elim.hepatic.CYP3A4.clspec", "elim.hepatic.CYP2C9.clspec"],
     "lower": 0.1, "upper": 10.0, "scale": "log",
     "reason": "the in-vitro split between the two enzymes is better determined than either absolute rate",
     "split_source": "reaction phenotyping, fm CYP3A4 0.72 / CYP2C9 0.28 (client report p.14)"}
  ]
}
```

*Every value above is illustrative. `Example-A` is the repository's own placeholder compound; the GFR ceiling 6.185
and the permeability 6.08e-07 are the real recorded numbers from the 2026-12-09 server run (§24) and are included
because they are already public in the repository's own validation log.*

### 9.7 What is collected from a client, and where it lands

| Collected | Where it enters | Where it lands |
|---|---|---|
| A technical proposal / request | `POST /projects:initiate`, marked as the proposal | DOCUMENT artifact → the brief (36 fields, each with a citation and a `FieldStatus`) |
| Any delivery of files (zip or loose): CSR, protocol, NCA output, concentration listings, demographics, CoA, dissolution reports, composition, bioanalytical summaries, labels, cover e-mail, CDISC SDTM (PC/EX/DM/PP as SAS transport) | the Data room | 16 reading checklists → quoted facts → decisions → the PK-Sim input sheet → **Send to the model** |
| Observed concentration–time data | the room's readers, the guided sheet reader, the client-data template, or figure digitisation | dataset artifacts with an origin, then `observed.json` per study for the campaign |
| Dissolution profiles | the room / the intake template | canonical profiles per product × role × strength × batch × apparatus × rpm × medium × pH × volume; f2; a Weibull fit proposed as release evidence |
| Literature parameter values | agent A2 over Europe PMC, plus PubChem / openFDA / ChEMBL read by code | evidence items, graded A–D, with the quote and page |
| The question of interest, context of use, applications, regulatory agencies | the room's question card | the brief; then the MAP's `objective`, `context_of_use`, `applications` |
| ICH M15 model influence and consequence ratings | the room (an agent drafts, a person confirms) | `MapRiskAssessment` under the MAP's hash |

**Mandatory vs optional** is expressed as the S0 readiness gate plus the slot catalogue's `if-silent` rules rather
than as schema requiredness: a CPF can be incomplete, and `check_completeness` + `unplaceable_parameters` +
`missing_expression_profiles` decide whether a campaign may start.

### 9.8 The project brief — the 52 collected fields, with their rules

`packages/project-model/src/modeler_project/brief.py` (567 lines) is the **one fixed structure every project has**.
Its own docstring states the discipline: *"Every field is a record, not a bare value: the value (and unit), its status,
the citations it was read from, a confidence grade and who changed it. What a document does not state is MISSING with a
question, never inferred."*

**Counted at this commit:** `FIELDS` holds **52** flat fields in 8 lettered sections, and `GROUPS` holds **4 repeating
groups** contributing **35** more field definitions per item — so a project with two products and three scenarios
carries 52 + 2×8 + 3×14 = 110 field records. **Five fields are `required`**: `drug.name`, `drug.modality`, `qoi.text`,
`qoi.context_of_use`, `qoi.applications`; the `scenarios` group additionally requires at least one item.

**Every field record carries the same envelope** (`FieldRecord`, `:56`):

| Envelope field | Type | Meaning |
|---|---|---|
| `value` | `Any` | typed by the field's `kind` (`text` · `number` · `enum` · `list` · `bool` · `multi`) |
| `unit` | `str \| None` | the field definition's unit where it has one |
| `status` | `FieldStatus` | **how the value got there** — the mandatory/optional/inferred/extracted axis, below |
| `citations` | `tuple[Citation]` | `{doc_sha256 (64 hex), page ≥ 1, quote (min 1), locator, source}` |
| `confidence` | `A \| B \| C \| D \| None` | the evidence grade |
| `note`, `by`, `at` | str, str, datetime | why it changed, who changed it, when |
| `decision` | `str \| None` | the Data room decision this record mirrors (`RoomDecision.id`), omitted from the dump when absent so a brief saved before P6 keeps its bytes |

**`FieldStatus` is the answer to "entered, extracted, inferred or generated"** (`:26-38`), and it is a closed set of
nine, with the code's own comments:

| Status | Meaning in code | Counts as a value? |
|---|---|---|
| `ENTERED` | typed by a person at project start (the drug name) | yes |
| `EXTRACTED` | stated in an uploaded document; **quote verified on the cited page** | yes |
| `RETRIEVED` | from a database record (e.g. PubChem), the record cited | yes |
| `COMPUTED` | derived by code from other fields (e.g. MW from the structure, RDKit) | yes |
| `EDITED` | changed by a person; the reason is in `note` | yes |
| `CONFIRMED` | reviewed and kept as it was | yes |
| `MISSING` | not stated anywhere yet; **a question is raised** | no |
| `NOT_APPLICABLE` | — | no |
| `DRAFTED` | written by an agent from the brief's other fields, **no document states it**: "not a value until a person confirms or changes it" | **no** |

The set that counts as a value is `VALUED` (`:40`), and `brief.value(path)` returns `None` for anything outside it —
so **an agent's draft is structurally incapable of being read as a project value.**

**The fields, by section:**

| § | Section | Fields (id · kind · allowed values) |
|---|---|---|
| **A** | Project | `proj.title` · `proj.client` (marked "confidential") · `proj.type` enum(new_drug_ind, nda, 505b2, generic_anda, biowaiver, lifecycle_change, research, other) · `proj.agencies` multi(FDA, EMA, PMDA, CDSCO, Health Canada, TGA, NMPA, MHRA, other) · `proj.deliverables` list · `proj.milestones` list |
| **B** | Drug substance | `drug.name`**\*** · `drug.code` · `drug.synonyms` list · `drug.salt_form` · `drug.dose_basis` enum(free_base, salt, unknown) · `drug.cas` · `drug.pubchem_cid` · `drug.smiles` · `drug.inchikey` · `drug.mw_free_base` g/mol · `drug.mw_salt` g/mol · `drug.modality`**\*** enum(small_molecule, large_molecule, other) · `drug.bcs_class` enum(I–IV, unknown) · `drug.bddcs_class` enum(1–4, unknown) · `drug.therapeutic_area` |
| **D** | Question and context of use (ICH M15) | `qoi.text`**\*** · `qoi.context_of_use`**\*** · `qoi.decision` · `qoi.applications`**\*** multi(the 19 APP codes) · `m15.influence` / `m15.consequence` (the *why*, in words) · `m15.influence_suggested` / `m15.consequence_suggested` enum(low/medium/high) — "a suggestion only: the rating counts once a person saves it" · `m15.influence_rating` / `m15.consequence_rating` enum — "rated by a person" · `m15.influence_differs` / `m15.consequence_differs` (why a person kept their rating against the agent's) · `acceptance.stated` · `acceptance.tier` enum · `m15.risk_justification` — "required when influence and consequence differ" · `acceptance.internal_target_pe` % |
| **G** | Model scope | `scope.platform` · `scope.model_type` enum · `scope.pbpk_model` enum(full, minimal — "a minimal PBPK model is not supported yet") · `scope.site_of_action` enum(systemic, local) · `scope.formulation_types` multi(**5 built**: solution, suspension, ir_tablet, ir_capsule, mr; **6 not built**: liposome, amorphous_solid_dispersion, long_acting_injectable, inhaled, dermal, other) · `scope.parent_metabolite` enum · `scope.pathways` multi(hepatic_metabolism, gut_wall_metabolism, renal_filtration, renal_secretion, biliary_excretion, transporter_mediated, other) · `scope.pathways_stated` list · `scope.nonlinearity` · `scope.ddi` · `scope.ehc` bool · `scope.pd` bool |
| **I** | Assumptions, exclusions, risks | `notes.assumptions` · `notes.exclusions` · `notes.risks` — all lists; the assumptions become the MAP's stated limitations |
| **C** | Products *(group)* | `name`**\*** · `role`**\*** enum(TEST, RLD, REFERENCE, SOLUTION, OTHER) · `dosage_form` · `strength` mg · `release` enum(IR, DR, ER, unknown) · `manufacturer` · `batches` · `attributes` |
| **E** | Scenarios *(group, **at least one required**)* | `population` · `route`**\*** enum(iv_bolus, iv_infusion, oral, subcutaneous, intramuscular, dermal, inhalation, other) · `dose` mg · `regimen` · `dosing_interval_h` · `n_doses` · `infusion_time_min` · `product` · `food_state` enum(fasted, fed) · `meal` · `co_medication` · `outputs` · `trial_design` · `studies` list ("kept by code, never typed") |
| **F** | Populations *(group)* | `kind`**\*** enum(healthy, patient, pediatric, hepatic_impairment, renal_impairment, pregnancy, elderly, ethnic, genotype, preclinical) · `age_range` · `sex` · `ethnicity` · `impairment_class` (Child-Pugh, eGFR) · `genotype` · `species` |
| **H** | Data plan *(group)* | `item`**\*** · `category`**\*** enum(the 15 `DATA_CATEGORIES`) · `provider`**\*** enum(CLIENT, LITERATURE, SPONSOR_TO_MEASURE, PREDICT, NOT_STATED) · `purpose` enum(model_building, internal_validation, external_validation, application_verification, supportive) · `due_date` · `format` |

Sections **J** ("Open questions") is declared in `SECTIONS` but carries no field: open questions are the separate
`Question` list (`id`, `field`, `question`, `answer`, `status ∈ open \| answered \| accepted_as_limitation`,
`raised_by`), and **an open question is itself a brief validation issue**.

**Validation — what blocks approval** (`validate_brief`, `:457`), five codes:

| Code | Rule |
|---|---|
| `MISSING_WITH_VALUE` | a MISSING field carries a value |
| `NO_CITATION` | an EXTRACTED or RETRIEVED value with no citation |
| `REQUIRED_MISSING` | a required field is MISSING, or a required group is empty |
| `INVALID_VALUE` | the value does not `coerce()` to the field's kind (a number that is not a number, an enum outside its options, a `multi` entry outside its list) |
| `OPEN_QUESTION` | any question still `open` |

**Two sub-structures the MAP depends on.** `SHORT_BRIEF` (27 ids) is "what the model, the MAP and the scope gates
read… everything else is a proposal note, kept for the report and never required". `START_REQUIRED` is only four ids;
the model risk is checked separately by **`risk_check`** (`:531`), which implements ICH M15 §2.1.5 directly:
`allowed_model_risk(influence, consequence)` gives the admitted tiers, equal ratings give that tier, different ratings
admit any tier between them **and demand a justification**, and a tier outside the admitted set is **refused** with the
reason written out. Its comment: *"The tier is never assumed (R0): until it is set, Start waits on it and the plan
refuses the signature."* `rating_disagreements` (`:504`) additionally tracks, per dimension, whether a person who kept
their rating against the agent's suggestion said why — and the reason **expires** when either the rating or the
suggestion changes later.

`DEFAULT_INTERNAL_TARGET_PE = 10.0` is applied where nobody set one (the owner, 2026-11-06: "apply the 10 % target
automatically without saving") and is marked UNVERIFIED in place.

### 9.9 Field dictionary of the other collected records

Each table below is generated from the frozen pydantic model named in its heading; "req." marks a required field.

**`EvidenceItem`** — one graded scientific value — `modeler_project/evidence.py:74`, **27 fields**:

| Field | Type | Notes |
|---|---|---|
| `id`, `req_id` | str, str\|None | the requirement it answers |
| `target` | str, req. | **the concrete CPF id** — "e.g. `bind.fu`, `elim.hepatic.UGT1A9.clspec`" |
| `value`, `unit` | float\|str\|None, str\|None | as stated in the source |
| `value_pksim`, `unit_pksim`, `conversion` | float\|None, str\|None, str | the converted value and the conversion applied |
| `source_type` | enum, req. | PUBLICATION · REGULATORY_REVIEW · OSP_LIBRARY · DATABASE · CLIENT_REPORT · CLIENT_FILE · PROPOSAL · PREDICTED · ASSUMPTION |
| `source` | `SourceRef` | `doc_sha256`, `page`, `locator`, `title`, `authors`, `year`, `doi`, `pmid`, `url` |
| `quote`, `extraction` | str, enum | the verbatim quote; TEXT · TABLE · FIGURE_DIGITIZED · CELL · MANUAL · COMPUTED |
| `conditions` | dict[str,str] | pH, species, matrix — the conditions the value holds under |
| `confidence`, `grade_reason`, `grade_rubric` | A–D (default **D**), str, str | "the rubric rule that gave the grade, and its version" |
| `flags`, `purpose`, `provider` | tuple[str], str, CLIENT\|LITERATURE | review flags; model_building by default |
| `state` | PROPOSED \| ACCEPTED \| REJECTED | |
| `proposed_by/_at`, `decided_by/_at`, `decision_reason`, `note` | | the full decision record |
| `proposed` | dict\|None | the Data room's proposal for a choice made on Inputs, "left out of the content when there is none" |

**`ObservedDataset`** — observed concentration–time or PK data — `modeler_project/datasets.py:89`, **25 fields**:
`id`, `kind` (`profile` \| `pk_parameters`), `study` (**validated as a `StudyRecord`**, MS-01 §3.1), `analyte`
(default `parent`), `matrix` (default `plasma`), `time_unit` (`h`), `unit` (`ng/ml`), `series`, `reported`, `origin`
(req.), `extraction`, `source`, `quote`, `digitization`, `purpose`, `provider`, `demographics_choice`, `proposed`,
`flags`, `state`, and the decision record. Two nested models carry the scientific substance:

- **`Series`** (`:45`): `name`, `statistic` ∈ individual \| arithmetic_mean \| geometric_mean \| median, `times`,
  `values` (**`None` = below LLOQ**), `error` aligned with `times` (**`None` at a point that states none**, "so one
  missing spread no longer drops the series' others"), `error_kind` ∈ SD \| SE \| CV% \| none, `n`, and `n_at`
  (per-point n, **omitted from the dump when uniform so a stored dataset keeps its bytes and its sha256**).
- **`Digitization`** (`:75`): `page`, `calibration` (x/y: p1, v1, p2, v2, scale), `pixels` per series,
  **`resolution`** (max data units per pixel — the digitisation uncertainty), `overlay_approved_by`, `crop`, `scale`.
- **`ReportedPK`** (`:64`): `parameter` ∈ AUC_last \| AUC_inf \| Cmax \| tmax \| t_half \| Ctrough \| CL/F \| Vz/F,
  with `value`, `unit`, `statistic`, `variability`, `quote`.

`demographics_choice` deserves its own line: `entered` \| `healthy_adult_default` \| `None`, documented as **"D-29:
never a silent default"** — a person must choose the OSP reference individual explicitly, and that choice becomes a
MAP limitation.

**`RequirementItem`** — one line of the data checklist — `modeler_project/requirements.py:59`, **26 fields**:
`req_id`, `label`, `kind` (parameter \| dataset \| formulation \| system), `target`, `group`, `template`, **`pksim`**
(the engine names) with **`pksim_status` ∈ HARVESTED \| TO_HARVEST \| NOT_APPLICABLE**, `unit`,
`criticality` ∈ REQUIRED \| CONDITIONAL \| OPTIONAL, `applies` ∈ yes \| no \| undetermined, `condition_text`,
`needed_for`, `data_category`, `provider` (10 values incl. STRUCTURE, LIBRARY, STUDY, PROPOSAL, NOT_NEEDED),
`provider_source` ("override" \| "data_plan[i]" \| "template default"), `provider_statement` (the proposal's own
words), `purpose`, `due_date`, `cross_check` ("also search the literature for a client-provided item"), `conditions`,
`plausibility`, `product`, `note`, `status` ∈ OPEN \| SATISFIED \| NOT_AVAILABLE \| WAIVED, `satisfied_by`.

**`DocumentRecord`** — `modeler_project/documents.py:131`, 10 fields, every one required: `name`, `kind`,
`media_type`, `size_bytes`, `sha256`, **`pages_sha256`** (the extracted pages hash separately from the bytes, so a
re-extraction is detectable), `n_pages`, `role`, `warnings`, `note`. Around it: `RelatesTo`, `Withdrawal`,
`Retrieval`, `FileTag`, `TagProposal`, `LibraryEntry`.

**`FeasibilityLine`** — `feasibility.py:31`: `feature`, `needed_because`, `status` ∈ SUPPORTED \| LIMITED \|
NEEDS_HARVEST \| NOT_SUPPORTED \| UNDETERMINED, `route` ("how it becomes supported (harvest a reference model, extend
the builder, MoBi …)"). **`ScopeGate`** (`:54`) is the Start-screen refusal (D-28): `gate` ∈ modality \| pbpk_model \|
site_of_action \| formulation_types \| routes, with `state` ∈ supported \| limited \| not_supported \| not_set, the
`message` naming what is not supported, and `supported` stating "what the builder makes today".

**`InputChoices`** — `inputs.py:174`, the four per-project choices P4 needs: `process` (pathway prefix → the PK-Sim
process internal name, for the ambiguous `CLspec/[Enzyme]` case), `formulation` (study id → CPF formulation name),
`excluded_studies` (study id → **why** it is left out), and `reasons` (choice key → why).

### 9.10 Sanitized JSON examples of the collected records

```json
{
  "brief_field": {
    "path": "drug.mw_free_base",
    "record": {"value": 408.5, "unit": "g/mol", "status": "EXTRACTED",
               "citations": [{"doc_sha256": "<64 hex>", "page": 1, "quote": "molecular weight 408.5 g/mol",
                              "locator": "Table 1", "source": "drug substance summary"}],
               "confidence": "A", "note": "", "by": "<user id>", "at": "2026-12-09T17:45:02Z"}
  },
  "evidence_item": {
    "id": "ev-0012", "req_id": "REQ-PHYS-004", "target": "bind.fu",
    "value": 0.02, "unit": "fraction", "value_pksim": 0.02, "unit_pksim": "", "conversion": "",
    "source_type": "PUBLICATION",
    "source": {"doc_sha256": "<64 hex>", "page": 7, "locator": "Table 2", "title": "<article title>",
               "authors": "<authors>", "year": 2019, "doi": "<doi>", "pmid": null, "url": null},
    "quote": "the fraction unbound in human plasma was 0.020",
    "extraction": "TABLE", "conditions": {"species": "human", "matrix": "plasma"},
    "confidence": "A", "grade_reason": "primary report, complete, quoted (evidence-grading 0.1 rule A1)",
    "grade_rubric": "evidence-grading@0.1", "flags": [], "purpose": "model_building", "provider": "LITERATURE",
    "state": "ACCEPTED", "proposed_by": "agent:A2/<run id>", "proposed_at": "2026-12-09T17:58:00Z",
    "decided_by": "<user id>", "decided_at": "2026-12-09T18:01:14Z", "decision_reason": "primary source, conditions match"
  },
  "observed_dataset": {
    "id": "ds-STUDY-101-R", "kind": "profile",
    "study": {"study_id": "STUDY-101-R", "route": "oral", "dose_mg": 389.93, "design": "SD", "n": 22,
              "formulation": "ir_tablet", "formulation_name": "tablet-R", "food_state": "fasted",
              "statistic": "mean_sd", "n_timepoints": 14, "lloq": 0.01, "matrices": ["plasma"],
              "demographics": {"population": "European_ICRP_2002", "sex": "FEMALE", "age_years": 37.86,
                               "weight_kg": 68.26, "proportion_of_females": 54.5, "sex_reason": "the study's own mix"}},
    "analyte": "parent", "matrix": "plasma", "time_unit": "h", "unit": "ng/ml",
    "series": [{"name": "mean", "statistic": "arithmetic_mean",
                "times": [0.5, 1.0, 1.5, 2.0, 3.0], "values": [412.0, 918.0, 1104.0, 967.0, 611.0],
                "error": [96.0, 180.0, 203.0, 175.0, 120.0], "error_kind": "SD", "n": 22}],
    "reported": [{"parameter": "Cmax", "value": 1104.0, "unit": "ng/ml", "statistic": "arithmetic_mean",
                  "variability": "CV 18.4 %", "quote": "Cmax 1104 (CV 18.4 %)"}],
    "origin": "CLIENT", "extraction": "TABLE", "purpose": "model_building", "provider": "CLIENT",
    "demographics_choice": "entered", "state": "ACCEPTED"
  },
  "dataroom_decision": {
    "id": "analysis-set:STUDY-101-R", "title": "Analysis set for STUDY-101-R's observed profiles",
    "question": "Which subjects' concentrations should the model be compared with?",
    "options": [{"id": "modeling", "label": "The modeling set (22 subjects)"},
                {"id": "client", "label": "The client's PK population (21 subjects)"}],
    "suggested": "modeling", "why": "one subject's samples are all below the LLOQ",
    "evidence": [{"file": "<file name>", "part": "Table 14.2.1", "line": 3}],
    "chosen": "modeling", "reason": "matches the CSR's stated PK population once the all-BLQ subject is excluded",
    "by": "<user id>", "at": "2026-12-09T17:51:08Z", "on_inputs": false
  }
}
```

*Every value above is illustrative; the field names are the code's.*


---

## 10. Existing project lifecycle

### 10.1 Artifact kinds and their phases

`packages/project-model/src/modeler_project/artifacts.py` defines **15** `ArtifactKind` members with a `PHASE_OF` map.
**`boundaries.toml` `[owners]` assigns exactly one writer module to each kind, with no exceptions** — verified during
this inspection: 15 enum members ↔ 15 owner keys, `[owner_exceptions]` empty.

| Phase | Kind | Sole owner module | What it holds |
|---|---|---|---|
| P0 | `document` | `modeler_project.documents` | every uploaded file, as quotable pages, with who added it, what it relates to, withdrawal and restore |
| P1 | `brief` | `modeler_project.brief_ops` | the project brief — 36 fields, each with a citation and a status (`ENTERED`/`EDITED`/`CONFIRMED`/`NOT_APPLICABLE`/agent-drafted) |
| P1 | `requirements`, `feasibility` | `modeler_project.data_plan` | the data plan derived from the UNVERIFIED requirement templates, and what the builder cannot yet produce |
| P2 | `evidence`, `access_request` | `modeler_project.evidence_register` | graded evidence items, conflicts, coverage, access requests for paywalled papers |
| P2/P3 | `dataset` | `modeler_project.dataset_register` | observed datasets with their origin |
| P3 | `client_submission` | `modeler_project.client_data` | the delivery, its delivery map and its readings |
| P3 | `dissolution` | `modeler_project.dissolution_register` | canonical dissolution profiles |
| P4 | `cpf`, `study_catalog`, `readiness` | `modeler_project.inputs` | the assembled CPF, the study catalogue with origins, and the readiness verdict |
| P5 | `model_plan` | `modeler_project.plan` | the ModelPlan canvas: split, roles, estimation plan, validation plan, applications, credibility |
| P5 | **`map`** | **`modeler_project.map_artifact`** | **the signed Modeling Analysis Plan** |
| P6 | `campaign` | *(nobody)* | `""` — the comment says why: "P6 campaigns live in the runner's own store and are linked by reference" |

### 10.2 Versioning, staleness, approval — IMPLEMENTED, and unusually careful

- **Write-once versions.** `v0001.json` … linked into place; a rewrite raises `ImmutableVersionError`.
- **Explicit lineage.** `derived_from: tuple[ArtifactRef, …]` names the *exact* upstream versions, never "the latest".
- **Idempotent commits.** Identical content *and* identical lineage returns the existing version with no new file and
  no audit event; any later version requires a non-blank `reason`.
- **Staleness is computed, never stored** — the docstring's reason: *"it cannot drift from the facts"*.
  `stale_reasons(version)` walks `derived_from` and yields human-readable strings: *"`<kind>/<id>@vN` no longer
  exists"*, *"`<kind>/<id>` changed: vN → vM (`<the new version's reason>`)"*, and **recursively** *"`<ref>` is itself
  stale"*, guarded against cycles.
- **Status priority** (`workspace.py:187-195`): `SUPERSEDED` → `STALE` → `APPROVED` → `DRAFT`. **A consequence worth
  naming:** an approved version that later goes stale reports **STALE, not APPROVED** — the approval is still on disk
  but the hash binding is only checked after the staleness gate. `map_artifact.signed_map` works around this
  explicitly, and the web surfaces it as a distinct refusal reason.
- **Approval refuses** a superseded version ("approve the latest version") and a stale one, quoting the reasons; it
  binds `record_sha256` to the version's hash and emits an `artifact.approve` audit event.
- **Impact preview** diffs prospective content against the latest **without saving** and attaches the transitive
  downstream set, with a per-kind effect statement and whether a new signature is needed; the MAP gets a special
  message — *"campaigns bound to it are invalidated"*.

### 10.3 Client data to MAP — the data flow

```mermaid
flowchart TB
  subgraph IN["Client delivery (any shape)"]
    F1["CSR / protocol / synopsis (PDF, DOCX)"]
    F2["Concentration listings, NCA output (XLSX, CSV)"]
    F3["CDISC SDTM PC/EX/DM/PP (SAS XPT)"]
    F4["Dissolution reports, CoA, composition"]
    F5["Technical proposal / request"]
    F6["Scanned pages (OCR)"]
  end

  subgraph ROOM["Data room — read, describe, check, decide"]
    direction TB
    READ["READ by code — no AI<br/>modeler_intake readers + OCR<br/>every file becomes quotable pages/cells"]
    DESC["DESCRIBE — A6..A10 + table_mapper<br/>the model returns a MappingSpec or a cite,<br/>NEVER a number (D3)"]
    EXEC["EXECUTE the MappingSpec by code<br/>values read from the cited cells"]
    CHK["CHECK by code — dataroom_rules.yaml 0.4<br/>analysis sets · NCA · dissolution · BE · f2"]
    DEC["DECIDE — a person settles each decision<br/>conflicts · dose basis · reference solubility ·<br/>analysis set · release fits · applications"]
    READ --> DESC --> EXEC --> CHK --> DEC
  end

  subgraph EV["Evidence and literature (P2)"]
    A2["A2 over Europe PMC (open access only)"]
    SS["PubChem · openFDA · ChEMBL, read by code"]
    GRADE["grade A-D by code<br/>evidence_grading.yaml 0.1 UNVERIFIED"]
    A2 --> GRADE
    SS --> GRADE
  end

  SEND{{"SEND TO THE MODEL<br/>SIGNED · step-up · basis sha256<br/>409 NOT_READY lists every blocker first"}}
  DEC --> SEND
  GRADE --> ASM

  subgraph P4["Inputs (P4) — build the CPF"]
    ASM["assemble by source-selection rule D-32<br/>within 10 % keep one with all sources;<br/>within 2-fold the best source;<br/>beyond that a person chooses; NEVER averaged"]
    SLOT["slot review — one slot per PK-Sim input<br/>matched / assumed / empty / to_be_fitted / default"]
    KID["read the simulated individual's kidney<br/>from PK-Sim -> GFR-fraction ceiling 1/(FF x fu)"]
    RDY{{"READINESS GATE<br/>completeness · every pathway placeable ·<br/>expression profiles present · real data · split"}}
    ASM --> SLOT --> KID --> RDY
  end

  SEND --> ASM

  subgraph P5["MAP (P5)"]
    PLAN["ModelPlan — the MS-01 default,<br/>equals generate_map when unchanged;<br/>userLocked choices; live validator"]
    EST["estimation plan — per parameter fixed or estimated,<br/>bounds proposed from fit_bounds.yaml 0.2 UNVERIFIED;<br/>inverted or implausible bounds REFUSED"]
    APP["applications — each template's inputs,<br/>never_default items are the person's to give;<br/>unsupported ones acknowledged as limitations"]
    GEN["generate_map(cpf, studies, split, question, tier, …)<br/>DETERMINISTIC · no LLM"]
    SIGN{{"SIGN (MIDD lead, step-up)<br/>content_sha256 frozen<br/>campaign inputs staged under prep/"}}
    PLAN --> EST --> APP --> GEN --> SIGN
  end

  RDY -->|ready| PLAN
  RDY -->|not ready| DEC

  SIGN ==> RUN(["RUN — the campaign, §12"])

  BLIND["D-15: external study values stay BLINDED<br/>until the MAP is signed; the reveal is audited"]
  BLIND -.-> P5

  AUD[("Hash-chained audit · write-once artifact versions<br/>computed staleness · approvals bound to a content hash")]
  ROOM -.-> AUD
  P4 -.-> AUD
  P5 -.-> AUD

  F1 --> READ
  F2 --> READ
  F3 --> READ
  F4 --> READ
  F5 --> READ
  F6 --> READ
```

### 10.4 Per-stage detail

| Stage | Inputs | Outputs | Responsible | Agents | Deterministic code | Approval | Persistence |
|---|---|---|---|---|---|---|---|
| **P0 initiate** | proposal + drug name + client files | project, membership, owner, DOCUMENT artifacts | `brief_api` | — | file reading, page extraction | — | artifact versions + audit |
| **P1 brief / Start** | the proposal | brief (36 fields), data plan, feasibility, ICH M15 ratings | `brief_ops`, `data_plan` | A1 drafts each field with its quote | PubChem identity + RDKit cross-check, requirement templates | each field **confirmed by a person**; ratings confirmed | artifacts |
| **P2 literature** | the data plan's literature items | evidence items graded A–D, conflicts, coverage, access requests | `evidence_register` | A2 (Europe PMC), A3 (tables) | unit conversion, grading, misfiling rules, quote verification | values flow in without a per-item decision (D-27); a person excludes | artifacts |
| **P3 client data / Data room** | the delivery | quoted facts, decisions, analysis sets, NCA, dissolution, BE, the PK-Sim input sheet | `dataroom/*`, `client_data` | A6–A10, table mapper, sheet reader, delivery pass, document reader | every number read from a cited cell; `dataroom_rules.yaml` | **the Send is signed**; every decision is a person's | the room's store + chained logs |
| **P4 inputs** | accepted evidence + the room's send | CPF, study catalogue, readiness | `inputs` | slot agents propose candidates (**no caller in a live room** — §25.2) | source-selection D-32, slot states, readiness gate, GFR ceiling from PK-Sim | a person accepts each slot value | artifacts |
| **P5 plan / MAP** | CPF + studies + question + tier | ModelPlan, then the signed MAP, then staged campaign inputs | `plan`, `map_artifact` | A5 proposes roles and fits, **checked by code**; `userLocked` is untouchable | `split_studies`, `generate_map`, the plan validator, bound checks | **MAP signature (Part 11 step-up)** | artifacts + `prep/` staging |
| **P6 run** | the signed MAP + CPF + observed | stage outcomes, rounds, the change ledger, the package | `local_runner`, `package_activities` | the strategist (deterministic in production) | the whole campaign | escalation decisions and the S4/S5 evaluation are signed | the runner's own store, by reference |

### 10.5 State transitions and error handling

- **Project step state** is computed from artifacts, not stored: `steps.py` derives `start_step`, `inputs_step`,
  `review_step`, `run_step` and `project_steps`.
- **A project is archived with a reason, never deleted** (`archive.py`), and every change is audited.
- **Campaign state** is `RUNNING` → `COMPLETED` | `ESCALATED` | `AWAITING_SIGNATURE`, with a persisted `resume` blob
  naming the request, the current CPF, the stages completed and the escalated stage.
- **Crash recovery**: `interrupt_orphaned_campaigns` marks campaigns a crash abandoned, under an exclusive lock;
  a stopped fit cannot be continued, by design.
- **A failure never hangs**: the stage catch-all converts any exception into a `FAILED` stage with the exception text
  as a finding.

### 10.6 The Data room's decisions, blockers and hand-off record

§4.5 maps this subsystem module by module; §10.3's diagram shows its shape. **This section is its substance**,
because a next-generation layer inherits whatever the room sends: the stage order, the decisions a person must settle,
what blocks the Send, and the record the Send writes.

**The division of labour, stated in the package's own docstring** (`dataroom/__init__.py`): *"The agents describe
(tables, quoted facts); code reads, checks and computes (`extract`, `clinical`, `invitro`, `assemble`); the modeler
decides (`store.decide`)."*

**The run's stage order** is fixed, "a fixed stage order, not a conversation": **read → question card → triage →
extract (+ a second, independently worded reading) → check → write**. `answer_cache.py` keys an agent's answer by
"every input that can change it", so a file already read the same way is not read again — a demo shown twice, a
delivery sent again in a new project, a run repeated after a fix.

**Decisions a person settles.** `RoomDecision` (`model.py:424`) carries `id` ("stable: e.g. `analysis-set:17-06-138`"),
`title`, `question`, `options`, `suggested`, `why`, `evidence` (source chips), then `chosen`, `reason`, `by`, `at` and
`on_inputs`. The decision kinds the room raises, each with its code location:

| Decision id | What it settles | Where raised |
|---|---|---|
| `applications` | which modelling applications the question implies | `checklist.py:203` |
| `dose-basis` | **the salt's or the free base's** — the +46 % defect's guard | `dosecard.py:356` |
| `<elimination>` | send the derived elimination pathways, or not | `elimination.py:207` |
| `analyte:<study>` | which analyte of a multi-analyte study is modelled | `assemble.py:1342` |
| `arm-product:<study>[:<arm>]`, `treatment-product:<study>:<code>`, `batch-product:<key>` | which product an arm, a treatment code or a batch is | `assemble.py:760, 783, 906, 952` |
| `food:<study>`, `fed-meal:<study>`, `fed-arm:<study>` | fed or fasted; which meal; whether a meal sits at dosing | `assemble.py:962, 978, 1006` |
| `analysis-set:<study>` | which subjects the model is compared with | `assemble.py:1813` |
| `population:<study>`, `sex:<study>`, `meal:<study>` | the individual's population, sex and meal template — **`on_inputs: true`**, so the room proposes and Inputs decides | `assemble.py:1826, 1840, 1854` |
| `dose-arms:<study>` | the dose groups of a study | `assemble.py:1734` |
| `release:<product>`, `release-model:<product>` | which dissolution profile is the release evidence, and its model | `assemble.py:1953, 1991` |
| `solubility-ref`, `solubility-bound` | the reference solubility, and whether a value **written as a bound** ("> 300 mg/mL") may be used, labelled | `assemble.py:1976, 1123` |
| `<media convention>` | the pH of media named without one (D4) | `assemble.py:1071` |
| subject exclusions, `no-one-excluded:<study>`, `sets-stand:<study>` | who is left out by hand, who the report leaves out, and what the client's statistical set stands for | `assemble.py:1427, 1440, 1453` |

**What blocks the Send.** `plan_publication` "builds and checks everything and writes nothing"; `publish` writes it.
The blockers are **~35 distinct conditions** in `publish.py:834-1233`, each phrased as what to decide. Grouped:

| Group | Examples, verbatim in substance |
|---|---|
| Decisions and the question | "decisions waiting: …" · "the question card is not confirmed" · "Start is not finished: …" · "the brief and the room's decisions differ: …" |
| Values | a value whose sources disagree ("choose one (enter it) before sending") · a value that "is not one number" · a value that **cannot be converted to PK-Sim's unit** · a value with **no unit at all** ("PK-Sim needs it in …") · two values chosen where one is sent |
| Solubility | the reference solubility has **no pH** (two forms: the picked row has none, or none was picked) · it has no value because it is only a bound |
| Formulation | particle dissolution without particle size and solubility · a Weibull fit that "did not give t50 and shape (too few time points)" · a chosen profile not in the room · a **modified-release** product (the MS-01 split classes it apart) · a product with **no release input at all** ("its data request asks for its dissolution") |
| Arms and administration | a treatment code whose meaning is unknown · a route the words do not settle · an IV arm whose **infusion time** is missing or unclear · an arm whose product is not known · fed-or-fasted unstated · a study that "does not say fed or fasted" |
| Meals | a meal at or before the dose with **no fed arm** · a fed arm whose meals are **all after the dose** · meals with no time · fed arms naming **different** meals |
| Design | a **multiple-dose** study: "the model is built from single-dose data" |
| Duplication | a study whose arms are already in the project through Delivery or Inputs ("nothing is loaded twice") |

**What the Send writes**, and its format — `publication_record`, format `dataroom-publication/1`
(`publish.py:75-150`), stored one file per publication at
`<root>/<tenant>/projects/<project>/dataroom/publications/<publication id>.json`:

```json
{"format": "dataroom-publication/1",
 "id": "pub-20261209T175700Z-3fa2c1",
 "at": "2026-12-09T17:57:00+00:00", "by": "<user id>", "reason": "A first model to start from",
 "signature_id": "<Part 11 signature id>", "signed_record_sha256": "<sha256 of the signed record>",
 "intent": "<the press it answers>", "by_name": "<as signed>", "manifestation": "<the signature as printed>",
 "basis_sha256": "<sha256 of `basis`, canonical JSON: sort_keys, separators (',',':'), UTF-8>",
 "basis": {"format": "dataroom-publication-basis/4",
           "rules": "<the room rules' label and version>",
           "question": {"card": {...}, "confirmed": true, "confirmed_by": "<user id>", "confirmed_at": "..."},
           "applications": {"chosen": "pbbm_bridging_vbe", "by_person": true, "ids": ["APP-11","APP-14"], "...": "..."},
           "decisions": [{"id": "dose-basis", "title": "...", "chosen": "salt", "by_person": true, "reason": "...",
                          "by": "<user id>", "at": "..."}],
           "open_requests": [{"id": "...", "area": "...", "title": "...", "why": "...", "wording": "...",
                              "checklist": "...", "input": "..."}],
           "nca_differ": [{"study_id": "...", "subject": "...", "metric": "AUC_inf", "difference_percent": 2.5,
                           "client": 1842.0}],
           "nca_reproduction": {"study_id": "...", "settings": {"integration": "linear-up/log-down",
                                "time_basis": "actual", "blq": "zero_before_first", "lambda_z": "best_r2"},
                                "compared": 120, "passed": 119, "explained": 1, "...": "..."},
           "blq": [{"study_id": "...", "lloq": 0.01, "unit": "ng/ml", "analysis_set": "modeling", "...": "..."}],
           "blinded_studies": 1,
           "notes": ["<each non-blocking remark: the fed meal not given to a fasted arm, water not stated, …>"],
           "room_basis": {"...": "what the brief, plan, MAP and VBE read"},
           "readings": {"<file sha256>": "r001"}},
 "evidence": [{"id": "...", "target": "bind.fu", "value": 0.02, "unit": "", "source_type": "CLIENT_REPORT",
               "provider": "CLIENT", "extraction": "TABLE", "note": ""}],
 "datasets": [{"id": "...", "study_id": "...", "n": 22, "route": "oral", "design": "SD", "formulation": "ir_tablet",
               "food_state": "fasted", "meals": [], "water_ml_per_kg": null, "demographics": {"...": "..."},
               "demographics_choice": "entered", "analyte": "parent", "matrix": "plasma", "note": ""}],
 "written": {"evidence": 14, "datasets": 2, "skipped": 0, "superseded": 0},
 "superseded": {"evidence": [], "datasets": []}}
```

**Where each sent item claims to come from** is itself a rule set, not a convention (`publish.py:14-24`): a value from
the client's files is `CLIENT_REPORT` / provider CLIENT with its file, place and quote; one only the delivery's
literature or label files give is `PUBLICATION` / LITERATURE; **a value a person entered is `ASSUMPTION`, extraction
MANUAL, with the person's reason in the note**; a pH by convention is `ASSUMPTION` labelled "by convention, not stated
(confirmed by …)", **never the sponsor's**; and a release fitted by code is `CLIENT_FILE` / COMPUTED with the profile,
the fit function and its version, the equation **and the engine check**.

**Sending again is idempotent and supersedes, never duplicates** (R3): an item's id follows what is sent, so identical
content is skipped; a new item for a target the room sent before **rejects the earlier one** with "superseded by
publication `<id>`" through the registers' own audited decide functions; and "one a person rejected elsewhere stays
rejected (said in the notes)".

### 10.7 The ModelPlan and its validator — the gate between P4 and a signed MAP

§11 describes the MAP; what *produces* it on the web path is the **ModelPlan** (`plan.py`, 1 178 lines), the P5 canvas
artifact. It is the object a person actually edits, and `map_from_plan` (`plan.py:1151`) turns it into the MAP.

**`ModelPlan`** (`plan.py:241`), 19 fields: `compound`, `studies` (`StudyView` per study), **`placements`**
(study id → `Placement{role ∈ S1|S2|S3|S5|S6|SUPPORTIVE, by, userLocked, reason, at}`), **`fits`** (CPF id →
`FitChoice{stages, lower, upper, scale, by, userLocked (default true), reason (min length 1)}`), **`held_fixed`**
(MS-01 candidates a person keeps fixed, D-37), **`fit_groups`** (`FitGroupChoice{members ≥ 2, lower 0.1, upper 10.0,
scale log, reason, split_source, by}` — reason and split source both required), **`structure`** (20 fields: objective,
context of use, model risk, budget, the food-effect and fed-solubility flags, planned applications, the analysis
templates, the brief's application codes, assumptions, internal target, `s2_elimination`, the M15 risk assessment,
what the Data room's send rested on, and `locked`/`reasons`), `default_rationale`, `default_limitations`, `rationale`,
`proposals`, `acknowledged`, `layout`, `fit_candidates`, `s2_elimination_ids`, `budgets`, `deviations`, and
**`kidney`** (the `KidneyRead` PK-Sim returned for this plan — the GFR ceiling; *"dropped on a rebase"*).

**`validate(plan, cpf, rows)`** (`plan.py:670-830`) is the live validator — *"Every MS-01 rule the canvas enforces.
**Errors block the signature; warnings need an acknowledgment.**"* Its rules, by id:

| Rule | Severity | What it refuses or warns about |
|---|---|---|
| `reason` | error | a manual move with no reason |
| `rule-4` | error | a FLAGGED study (DDI, PGX, SPECIAL, PRECLINICAL) placed in S1–S3 — "MS-01 §3.3 rule 4 never lets it train S1–S3"; a **core** study placed in S6; a non-S5 class placed in S5 |
| `stage` | error | a study whose class trains **no** stage, or trains a different one than its placement |
| `rule-5` | error | a fed study fitted **when food effect is the question** (MS-01 §3.3 rule 5) |
| `profile` | error | a training study with **no concentration profile** ("PK parameters or individual data only") |
| `judged` | warning | an S5 study with no profile: "the current campaign cannot judge it" |
| `real-data` | warning | a non-SUPPORTIVE study whose origin is not real: "the S4/S5 evaluation judged on it **cannot be signed**" |
| `rule-1` | warning | **no IV study trains S1** ("distribution and clearance are identified from oral data, confounded with bioavailability"); no fasted oral study trains absorption |
| `rule-3` | warning | a category (fasted oral, fed, multiple-dose) with ≥ 2 studies and **no external one** |
| `fit` | error | a fit target that is not a numeric CPF parameter; stages outside S1–S3; lower ≥ upper; **a start value outside its bounds**; a log scale with a non-positive lower bound; plus `fit_findings` (which include the **GFR ceiling** and the `fu` upper bound) |
| `fit-candidate` | warning | a fit at a stage where the parameter is **not an MS-01 candidate** |
| `fit-data` | warning | a fit whose stages **no study trains**, "so nothing will fit it" |
| `fit-group` | error | a member not estimated; a member in two groups; a member without a positive start; members with **no common stage**; factor bounds that do not contain 1 |
| `budget` | warning | a fit stage whose share of the budget is **at or below the 900 s fit reserve**, with the arithmetic: "its fit cannot run, so the stage escalates. More than *N* h leaves it time" |
| `application` | error | every problem an analysis template reports, plus a VBE crossover with **one subject** ("a crossover's 90 % confidence interval needs two subjects; the engine refuses fewer") |
| `application-unsupported` | warning | each `not_supported` or `partial` application code, **with `APPLICATION_SUPPORT`'s own reason** |
| `slot` | error | every required slot with no how-filled state — "'empty and unnoticed' is not one" |
| `room-applications`, `room-roles` | warning | the Data room's question or per-study use **disagrees with the plan** |
| `risk` | error | the model risk is unset: "it decides the acceptance criteria every round is judged by (ICH M15), and it is **never assumed**" |
| `target` | error | an internal target **looser** than the tier allows — "MS-01 §8 allows a stricter target only" |

`blocking()` returns every error plus every unacknowledged warning; `map_limitations` turns the acknowledged ones into
the MAP's stated limitations. **Agent proposals** enter as `Proposal` rows (PENDING → ACCEPTED/REJECTED) and never as
plan content, and `keep_locked` preserves a person's `userLocked` structure keys across a rebase.

---

## 11. Existing MAP architecture

### 11.1 What a MAP is — IMPLEMENTED

**MAP = Modeling Analysis Plan**, the ICH M15 pre-specified plan. Its generator is
`packages/pbpk-domain/src/pbpk_domain/campaign/map.py` (712 lines, **locked**). The module's own opening sentence:

> "The MAP is the signed, versioned plan a campaign runs against: objective and context of use, the CPF parameter
> table with source and fit policy, the study catalogue with class/score/assignment and the split rationale, the
> per-stage plan (permitted fit candidates, branches, budgets, max rounds), the acceptance tier and criteria, the
> diagnostics ruleset version, the engine image and software versions, seeds, and what triggers escalation. It is
> generated deterministically from the CPF, studies, split, question and tier; signing freezes a version, and any
> change after signing produces a new version whose predecessor's campaigns are invalidated."

**It is a document, a schema and an execution input at once — but not a graph.** Concretely:
- a **document**: it is embedded in the Modeling Analysis Report and is what a regulator reads;
- a **schema**: a frozen pydantic model with a canonical content hash;
- an **execution input**: `build_round_snapshot` turns its `scenarios` into simulations, `plan_stage` reads its
  `stage_plan` to decide what each stage does, `_limits` takes each stage's budget and round cap from it, and
  `diagnose_round` reads its scenarios for each study's route and dose;
- **not a graph**: there are no prerequisites, no edges, no parallel branches and no conditional activities in the
  schema or anywhere that reads it.

### 11.2 The MAP schema

```
MapDocument (frozen)
├─ version: int = 1                        incremented by revise(); DRAFT again
├─ compound, objective, context_of_use     the question of interest in words
├─ food_effect_in_question: bool           changes the split (MS-01 §3.3 rule 5)
├─ model_risk: Rating                      low | medium | high (ICH M15 §2.1.5)
├─ cpf_parameters: tuple[MapParameter]     id, value, unit, status, source, fittable_stages,
│                                          bounds{lower,upper,scale}, plausibility, grade (A–D)
├─ studies: tuple[MapStudy]                study_id, study_class, score, assignment
├─ split_rationale: tuple[str]             one sentence per decision
├─ split_limitations: tuple[str]           one sentence per limitation  ← the honesty channel
├─ stage_plan: tuple[MapStagePlan]         stage, budget_seconds, fit_candidates, branches, max_rounds
├─ scenarios: tuple[MapScenario]           the simulation plan — 34 fields, §11.5
├─ diagnostics_ruleset_version: str        pinned at generation
├─ acceptance: MapAcceptance               tier, ruleset id@version, the criteria themselves, internal_target_pe
├─ engine_image_digest: str                sha256:<hex> or catalog:sha256:<hex>
├─ software_versions: dict[str,str]
├─ seeds: dict[str,int]
├─ escalation_triggers: tuple[str]         8 named triggers, §11.6
├─ status: DRAFT | SIGNED
├─ signature: MapSignature | None          printed_name, meaning, signed_at, signature_id, content_sha256
├─ supersedes_sha256: str | None           set when this version replaces a signed one (D-14)
├─ model_system_sha256: str | None         a multi-compound system's content hash
├─ applications: tuple[MapApplication]     template + pinned template_version + the person's inputs
├─ risk_assessment: MapRiskAssessment      the ICH M15 ratings and WHY, incl. ratings kept against the agent's
│                                          suggestion with the person's reason
└─ fit_groups: tuple[MapFitGroup]          name, members, factor bounds, scale, reason, split_source
```

### 11.3 Generation, identity and lifecycle

**Generation** — `generate_map(...)` (`map.py:~635-712`) is a **pure, deterministic, keyword-only function**. Inputs:
`compound`, `cpf`, `studies`, `split`, `objective`, `context_of_use`, `food_effect_in_question`, `model_risk`,
`engine_image_digest`, `software_versions`, `seed`, `campaign_budget_seconds`, `diagnostics_ruleset_version`,
`meal_template`, `sampling_end_h`, `system`, `applications`, `internal_target_pe`, `grades`, `risk_assessment`.
**No agent participates in MAP generation.** The web path is `plan.map_from_plan` → `plan_api.py:606-685`, where the
ModelPlan canvas supplies the person's locked choices and the MAP is then generated from them.

**Identity** — `content_sha256()` hashes the plan's *substance*: everything except `status`, `signature` and the hash
itself, with unset optional fields popped so that "a MAP with no application, no parameter bounds or plausibility, no
internal target, no M15 assessment, no fit group and no stated sex share hashes as it did before those existed, so the
signatures already given stay valid." This backwards-compatibility discipline is itself notable.

**Signing** — `sign(printed_name, meaning, signature_id, when)` refuses a MAP that is already signed and refuses one
whose applications are incomplete (a `never_default` input is never filled in), then binds the content hash into a
`MapSignature`. On the API path this is a Part 11 step-up signature by a `modeler-reviewer` (the MIDD lead), the
record id must be `"{project_id}/…"` **and** the bytes must be a MAP that this project staged — two checks added after
named incidents the comments record: a curator approving their own MAP, and "any member signed them on any bytes: the
signature register listed the forged escalation decision, MAP or intake confirmation beside the real ones".

**Revision** — `revise(**changes)` returns a new **DRAFT** at `version + 1` with `supersedes_sha256` set to the old
version's content hash, and `invalidates_prior_campaigns` becomes true. This is D-14: a deviation after signature is a
new MAP version, not an edit.

**The CPF-vs-MAP guard (D-36)** — `cpf_differences(doc, cpf)` reports every departure of a campaign's CPF from the
signed parameter table: a parameter on one side only, or a different value, unit, status, fit stages, bounds or
plausibility range, plus fit-group differences. Outside a development deployment the start is **refused**; a
development run records the departures as S0 findings. A MAP signed before bounds were recorded is compared only on
what it recorded.

**Acceptance is frozen at signing (D-35)** — `MapAcceptance.as_ruleset()` returns the criteria the MAP recorded, with
the comment: *"a campaign is judged by the criteria that were signed, not by the ruleset file at run time."* This is
the post-hoc-acceptance-change control, implemented.

### 11.4 Does the MAP govern scientific strategy, or merely map data into computational inputs?

**Both — but the strategy it carries is MS-01's, identical for every project.**

| It governs (strategy) | It maps (data → inputs) |
|---|---|
| The internal/external data split, with a sentence of rationale and a sentence of limitation for each decision | Each internal and external study → a `MapScenario` that `build_round_snapshot` turns into a simulation |
| Which parameters may be fitted at which stage, and within which bounds and on which scale | Each CPF parameter → a row of the signed parameter table with its source, grade and bounds |
| The acceptance tier, its criteria **verbatim**, and any stricter internal \|PE\| target | The engine image digest and software versions a run must match |
| The diagnostics ruleset version the loop will reason with | Seeds |
| Time budget per stage and round cap per stage | The applications and their pinned template versions and inputs |
| The eight escalation triggers | The model system's content hash |

**What makes the strategy generic:** `STAGE_PLAN` (`map.py:45-82`) and `BUDGET_FRACTION` (`:85-88`) are **module-level
constants**. What varies per project is: which stages are planned at all (SM only when a metabolite study trains it);
which studies each stage simulates; the budget *scale*; the acceptance tier (from the model-risk rating); the fit
bounds and plausibility ranges per parameter; the fit groups; and the applications. **There are no
application-specific MAP templates for the stage plan.**

### 11.5 What the MAP represents, and what it does not

| Concern | In the MAP? | Evidence |
|---|---|---|
| Biological mechanisms | **No** — only parameters and process bindings. A mechanism catalogue exists as a *schema* with **zero entries** (`mechanisms/catalog.py`; verified at runtime: version 0.1, 0 mechanisms) | §19 |
| Scientific hypotheses | **No** | §19 |
| Parameters and bounds | **Yes** — `MapParameter.bounds`, `.plausibility`, `.fittable_stages`, `.grade` | `map.py:116-137` |
| Data → simulation mappings | **Yes** — `MapScenario`, 34 fields | below |
| Simulation dependencies | **No** — scenarios are a flat tuple with a `stage` label; order comes from the fixed stage sequence | `local_runner.py:479` |
| Calibration / validation separation | **Yes, explicitly** — `MapStudy.assignment` ∈ INTERNAL/EXTERNAL/SUPPORTIVE, frozen before any fitting, with D-15 blinding of external values until signature | `split.py`, `blinding.py` |
| Activity prerequisites | **No** | — |
| Parallel activities | **No** at the stage level; parallelism exists only *inside* a round (fit starts, VPC populations) | `_run_jobs` |
| Conditional activities | **Partially** — a stage is `SKIPPED` with a documented reason when no study trains it, and `absent` when the MAP does not plan it. That is the only conditionality | `stage_coverage`, `plan_stage` |
| Editable / versioned / reviewable | **Yes** — DRAFT → SIGNED, `revise()` supersedes, a full artifact history with diffs, and a review surface | `map_artifact`, `workspace.history` |
| RUN results amending the MAP | **Partially, and only by a signed human decision** — the S5 feedback cycle's "learn" path writes a derived MAP (`feedback.learn_map`), reachable *only* from `resolve_escalation(action="learn")` after `check_learn` passes, with a signature. An automatic amendment does not exist | §12.7 |
| Engine-executable instructions | **No** — the MAP carries *scenarios*, not snapshots. The executable model is regenerated from the CPF at run time; this is what makes the CPF the system of record | `build_round_snapshot` |

**`MapScenario`** is the data-to-input mapping, **34 fields** (counted from `MapScenario.model_fields`): `study_id`, `stage`, `route`, `dose_mg`, `dose_per_kg`,
`infusion_time_min`, `formulation`, `food_state`, `meal_template`, `meals`, `inactive_processes`,
`default_simulation_values`, `solver`, `water_ml_per_kg`, `n_subjects`, `population`, `sex`, `age_years`,
`weight_kg`, `height_cm`, `study_class`, `formulation_name`, `dosing_interval_h`, `n_doses`, `dose_phases`,
`sim_end_time_h`, `published_individual`, `analyte`, `product`, `analyte_output`, `gated`, `vpc_age_min`,
`vpc_age_max`, `proportion_of_females`. Two deserve comment: **`sim_end_time_h`** is the study's last sampling time,
because otherwise "the prediction is scored on a shorter window than the observation"; **`gated`** says whether the
scenario enters the acceptance gate and the fit at all — a metabolite measured at a parent stage is *reported beside*
the gate, not judged by it.

### 11.6 The stage plan and escalation triggers, verbatim from code

```
STAGE_PLAN (campaign/map.py:45-82)         fit_candidates                                              branches                      max_rounds
S0  readiness                              ()                                                          ()                            1
S1  IV disposition                         elim.hepatic.{enzyme}.clspec · .kcat ·                      dist.partition_method ·       4
                                           elim.hepatic.total.plasma_clearance · transp.{name}.kcat ·   dist.permeability_method
                                           phys.logp · elim.renal.gfr_fraction · elim.renal.ts_clspec ·
                                           perm.cellular · bind.fu
S2  oral absorption (fasted)               perm.intestinal · phys.solubility.ref · elim.ehc_fraction ·  ()                            4
                                           elim.hepatic.{enzyme}.km · .vmax · transp.{name}.kcat
                                           (+ S2_ELIMINATION only where the signed plan allows it)
S3  formulation / fed                      form.{name}.weibull.t50 · .shape · food.fed_solubility_factor ()                           2
SM  metabolites (v1.3, UNVERIFIED)         {metabolite}::elim.hepatic.{enzyme}.clspec · .kcat ·         ()                            4
                                           ::transp.{name}.kcat · ::elim.renal.gfr_fraction ·
                                           ::formation · ::phys.logp
SJ  joint refinement (v1.1, UNVERIFIED)    "fitted in S1–S3"                                           ()                            1
S4  internal validation                    ()                                                          ()                            1
S5  external validation                    ()                                                          ()                            1
S6  prediction + applications              ()                                                          ()                            1
S7  report and package                     ()                                                          ()                            1

BUDGET_FRACTION: S0 1 % · S1 20 % · S2 20 % · S3 7 % · SJ 15 % · S4 5 % · S5 5 % · S6 20 % · S7 7 %
                 (when SM is planned it takes 10 % and every other stage keeps 90 % of its share)

ESCALATION_TRIGGERS (map.py:90-99), signed into every MAP:
  maximum rounds reached without passing the gate
  stage time budget exhausted
  a fitted parameter sits at its bound
  two fitted parameters correlate > 0.95 after fixing one
  CV > 50 % on a parameter the question of interest depends on
  no permitted diagnostic action left to try
  multiple-dose accumulation mismatch (possible time-dependent clearance)
  external validation fails (decision tree §6.6)
```

### 11.7 Sanitized representative MAP instance (abridged, from the real schema)

```json
{
  "version": 1,
  "compound": "Example-A",
  "objective": "Support a site-change biowaiver by predicting the bioequivalence of the test and reference tablets.",
  "context_of_use": "PBBM supporting a post-approval site change; the model is the key evidence for the BE conclusion.",
  "food_effect_in_question": false,
  "model_risk": "high",
  "cpf_parameters": [
    {"id": "phys.mw", "value": 408.5, "unit": "g/mol", "status": "FIXED",
     "source": "Publication", "fittable_stages": [], "grade": "A"},
    {"id": "perm.intestinal", "value": null, "unit": "cm/min", "status": "DERIVED",
     "source": "calculated by PK-Sim", "fittable_stages": ["S2"],
     "bounds": {"lower": 1e-08, "upper": 0.001, "scale": "log"},
     "plausibility": [1e-08, 0.001], "grade": null},
    {"id": "elim.renal.gfr_fraction", "value": 4.25, "unit": null, "status": "PREDICTED",
     "source": "assumed", "fittable_stages": ["S1", "S2"],
     "bounds": {"lower": 0.0, "upper": 6.185, "scale": "linear"},
     "plausibility": [0.0, 6.185], "grade": "D"}
  ],
  "studies": [
    {"study_id": "STUDY-101-R", "study_class": "PO-IR-FASTED", "score": 528.0, "assignment": "INTERNAL"},
    {"study_id": "STUDY-101-T", "study_class": "PO-IR-FASTED", "score": 528.0, "assignment": "EXTERNAL"}
  ],
  "split_rationale": [
    "1 PO-IR-FASTED study trains S2: the highest-information fasted oral study is INTERNAL.",
    "1 PO-IR-FASTED study is held out as EXTERNAL validation."
  ],
  "split_limitations": [
    "No IV-SD study: distribution and clearance are identified from oral data at S2 (decision tree §6.1).",
    "No fed or formulation study: S3 has nothing to fit.",
    "Only one dose level: dose dependence cannot be assessed."
  ],
  "stage_plan": [
    {"stage": "S0", "budget_seconds": 288, "fit_candidates": [], "branches": [], "max_rounds": 1},
    {"stage": "S1", "budget_seconds": 5760, "fit_candidates": ["elim.hepatic.{enzyme}.clspec", "..."],
     "branches": ["dist.partition_method", "dist.permeability_method"], "max_rounds": 4},
    {"stage": "S2", "budget_seconds": 5760,
     "fit_candidates": ["perm.intestinal", "phys.solubility.ref", "elim.ehc_fraction", "..."],
     "branches": [], "max_rounds": 4}
  ],
  "scenarios": [
    {"study_id": "STUDY-101-R", "stage": "S2", "route": "oral", "dose_mg": 389.93, "dose_per_kg": false,
     "infusion_time_min": null, "formulation": "ir_tablet", "formulation_name": "tablet-R",
     "food_state": "fasted", "meal_template": null, "meals": [], "n_subjects": 22,
     "population": "European_ICRP_2002", "sex": "FEMALE", "age_years": 37.86,
     "weight_kg": 68.26, "height_cm": null, "study_class": "PO-IR-FASTED",
     "sim_end_time_h": 24.0, "gated": true, "vpc_age_min": 27.86, "vpc_age_max": 47.86,
     "proportion_of_females": 54.5},
    {"study_id": "STUDY-101-R", "stage": "S4", "route": "oral", "dose_mg": 389.93, "...": "re-simulated, never fitted"}
  ],
  "diagnostics_ruleset_version": "0.7",
  "acceptance": {
    "tier": "high",
    "ruleset": "pbpk-acceptance-criteria@2026.3-draft",
    "criteria": {
      "description": "PBPK replaces clinical data or is the key source for labeling",
      "pk_parameters": {"AUC": {"max_fold": 1.25}, "Cmax": {"max_fold": 1.25}},
      "ddi_ratios": {"AUCR": {"max_fold": 1.25}, "CmaxR": {"max_fold": 1.25}},
      "min_fraction_within": 1.0,
      "prediction_error": {"max_abs_pct": 10, "strict": true, "parameters": ["AUC", "Cmax"],
                           "roles": "all", "min_fraction_within": 1.0}
    },
    "internal_target_pe": 10.0
  },
  "engine_image_digest": "catalog:sha256:4ae49f74…",
  "software_versions": {"ospsuite": "12.4.4", "parameteridentification": "2.2.0", "r": "4.6.1"},
  "seeds": {"campaign": 20261209},
  "escalation_triggers": ["maximum rounds reached without passing the gate", "..."],
  "applications": [
    {"template": "vbe-crossover", "template_version": "0.2.0-draft",
     "inputs": {"test_formulation": "tablet-T", "reference_formulation": "tablet-R",
                "n_subjects": 24, "n_trials": 100, "seed": 20261209, "pos_threshold": 0.8}}
  ],
  "risk_assessment": {
    "influence": "high", "influence_why": "the model is the key evidence for the BE conclusion",
    "consequence": "medium", "consequence_why": "a wrong conclusion would require a repeat BE study",
    "tier_justification": "the more influential of the two drives the tier (M15 §2.1.5)",
    "kept_against_suggestion": []
  },
  "fit_groups": [],
  "status": "SIGNED",
  "signature": {"printed_name": "<MIDD lead>", "meaning": "Approved",
                "signed_at": "2026-12-09T18:06:59Z", "signature_id": "<uuid>",
                "content_sha256": "71d66018dd8b…"},
  "supersedes_sha256": null
}
```

### 11.8 The MAP's API and consumers

| Operation | Endpoint / symbol |
|---|---|
| View the plan and its validation | `GET …/plan:view`, `plan_api.py` (19 operations under the `plan` tag) |
| Generate and sign | `POST …/plan:sign` → `plan.map_from_plan` → `MapDocument.sign` → `map_artifact.record_signed_map` |
| Read the signed MAP | `map_artifact.signed_map` (the sole reader/writer of `MAP/main`) |
| Validate an ICH M15 table | `POST /api/v1/m15/validate` |
| Consumers in the run | `plan_stage` (stage kind and studies), `_limits` (budget and round cap), `build_round_snapshot` (scenarios), `_build_fit_request` (bounds, gated scenarios), `diagnose_round` (route and dose per study), `evaluate_round` (the signed acceptance criteria), `run_guard.map_signed` (the start gate), `campaign_mar` (the report) |

---

## 12. Existing RUN architecture

### 12.1 Direct answer: what kind of thing is the RUN?

**A combination, in four layers — and crucially *not* an agent loop and *not* a workflow graph.**

| Layer | What it is | Evidence |
|---|---|---|
| 1 | A **fixed, data-parameterised stage sequence**. `CAMPAIGN_STAGES = ("S0","S1","S2","S3","SM","SJ","S4","S5","S6","S7")` (`modeler_contracts/runs.py:~190`), iterated with a plain `for stage in request.stages`. **No transition table, no state variable, no event dispatch, no dependency graph.** Only `(cpf_uri, cpf_sha)` and a `completed` list carry across | `local_runner.py:479`, `:558`; Temporal twin at `campaign.py:353` |
| 2 | A **five-way dispatch on the stage's kind**, decided from the signed MAP before the stage's first round: `absent` → skip · `joint` → `_run_joint` · `validate` → `_run_validation` · `predict` → `_run_prediction` · `report` → `_run_package` · else → `_run_stage`. The kind itself is static stage membership | `plan_stage` (`campaign_activities.py:167-195`); dispatch at `local_runner.py:519-529` |
| 3 | A **bounded round loop inside fit stages only**, with exactly one data-dependent branch. Three exits: gate passed, escalation, or a limit (budget or round cap). The only feedback into the next iteration is `pending_action` + `pending_bounds_override` (and only a `fit` or `fix_and_refit` action changes anything — §12.5) | `_run_stage` (`local_runner.py:620-683`) |
| 4 | The round itself is a **fixed activity chain, written longhand** | `_run_round` (`local_runner.py:1002-1055`) |

The round's chain, verbatim in order:
`build_round_snapshot` → *(if it built something)* `prepare_round_job` → engine → `read_back` →
*(if `needs_fit`)* `collect_pkml_inputs` → `plan_jobs` → N parallel PI starts → `assess_fit_round` →
`run_round` (apply the estimates) → **re-simulate the fitted CPF (`phase="postfit"`)** → `run_round` again →
`evaluate_round` → *(if the gate passed)* `prepare_vpc_jobs` → `evaluate_vpc` →
*(if not)* `diagnose_round` → `choose_action`.

### 12.2 MAP-to-RUN execution

```mermaid
sequenceDiagram
  autonumber
  actor U as Owner / MIDD lead
  participant API as modeler_api<br/>campaign_api + run_guard
  participant EX as LocalExecutor<br/>(daemon thread, in-process)
  participant AC as campaign_activities
  participant D as pbpk_domain (L0)
  participant AG as strategist (L4)
  participant E as engine (PK-Sim)
  participant W as CampaignArtifactWriter

  U->>API: POST /projects/{id}/campaigns
  API->>API: GATE 1 a signed MAP this server staged for THIS project
  API->>API: GATE 2 signed stage budgets
  API->>API: GATE 3 the CPF matches its MAP (D-36)
  API->>API: GATE 4 one campaign at a time (file lock held across check AND first write)
  Note over API: gates 1-3 are NO-OPS in a development deployment
  API->>EX: start_campaign(CampaignRequest) on a daemon thread
  EX->>W: engine identity + image digest stamped on the record

  EX->>AC: plan_campaign — S0 READINESS (no engine)
  AC->>D: check_completeness · unplaceable_parameters · missing_expression_profiles
  AC->>AC: _map_departures — CPF vs the signed MAP (D-36)
  alt not ready
    AC-->>EX: S0Readiness(ready=false, findings)
    EX->>W: S0 ESCALATED
    EX-->>U: campaign ESCALATED before any engine run
  end

  loop for stage in ("S1","S2","S3","SM","SJ","S4","S5","S6","S7")   ← a plain for, fixed order
    EX->>AC: plan_stage(stage) — read the signed MAP
    alt the MAP does not plan this stage
      AC-->>EX: kind "absent" → skip entirely
    else nothing trains it
      AC-->>EX: skip_reason → stage SKIPPED with a DOCUMENTED LIMITATION, CPF unchanged
    end
    EX->>EX: _limits — budget and round cap from the request, else the SIGNED MAP, else defaults<br/>(the source is written into the stage notes)

    alt kind == "fit"  (S1, S2, S3, SM)
      loop round_index = 1 .. max_rounds   ← bounded
        EX->>AC: build_round_snapshot(RoundContext)
        AC->>D: build_stage_snapshot from the CPF + this stage's MAP scenarios
        AC->>E: simulate (export_pkml when a fit is pending)
        opt needs_fit
          AC->>AC: _build_fit_request → build_fit_spec
          AC->>E: N parallel parameter_identification starts
          E-->>AC: pi_result.json x N → assess_fit_round
          AC->>AC: apply the best estimates → NEW CPF VERSION (FITTED + uncertainty)
          AC->>E: RE-SIMULATE the fitted CPF (phase "postfit")
        end
        AC->>D: evaluate_round — NCA at the observed times, acceptance vs the SIGNED criteria
        alt gate passed
          opt S1 / S2
            AC->>E: VPC — 100 individuals; >= 80 % of points inside the 5-95 % band
            alt VPC fails
              AC-->>EX: ESCALATE "vpc_coverage_below_80" (no fit action addresses variability)
            end
          end
          AC-->>EX: stage PASSED
        else gate failed
          AC->>D: diagnose_round — evidence -> cause -> ORDERED PERMITTED ACTIONS (diag_rules 0.7)
          alt escalate rule fired, or no permitted action left
            AC-->>EX: ESCALATE with the reason and the actions tried
          else
            AC->>AG: choose_action(permitted_actions)
            Note over AG: production passes NO decider -> the FIRST not-yet-tried permitted action.<br/>The LLM path exists and has NO production caller.
            AG-->>AC: ActionChoice(action_id, rationale, source="fallback")
            AC-->>EX: carry pending_action + bounds into the next round
          end
        end
      end
      opt the stage changed the CPF
        EX->>EX: NO-REGRESSION GATE — re-judge every earlier passed stage;<br/>remedy = one joint fit (SJ); else ESCALATE "regression"
      end
    else kind == "validate"  (S4, S5)
      EX->>AC: ONE judge-only round — simulate the final CPF and judge it, NEVER fit
      alt it fails
        AC-->>EX: ESCALATE (S5 adds a feedback diagnosis: limitation / learn / new evidence / stop)
      end
    else kind == "predict"  (S6)
      EX-->>U: AWAITING_SIGNATURE — the S4/S5 evaluation must be signed first (MS-01 §4 S6, D5)
      U->>API: signed approval in the review inbox
      API->>EX: resume
      EX->>E: sensitivity + 200-sample uncertainty -> AUC/Cmax intervals; VBE if the MAP pins it
    else kind == "report"  (S7)
      EX->>AC: bundle · MAR · M15 table · FRESH-ENGINE RE-RUN of every snapshot
      AC->>AC: compare the re-run with the bundle at 1e-6
      AC->>AC: package.zip released ONLY if the reproduction passed with no report issue
    end
    EX->>W: stage status · notes · rounds · change ledger · GoF series · resume blob (after every stage)
  end
  EX-->>U: COMPLETED | ESCALATED | AWAITING_SIGNATURE
```

### 12.3 Entry points and execution planning

| Entry | Path |
|---|---|
| Web, Data-room project | Run screen → `RunStart.tsx` → `POST /api/v1/projects/{id}/campaigns` with the MAP's own staged campaign body, **no further signature** |
| Web, hand-uploaded studies | `RunCampaignButton.tsx` → `campaign:prepare` → show → MIDD-lead `map_approval` signature → start |
| API | `POST /api/v1/projects/{id}/campaigns` (both doors land here, behind the four gates) |
| Headless / verification | `deploy/reference/run_reference.py` (published OSP models, as-is or refit), `deploy/proof/run_t56.py` (the end-to-end trace kit), `deploy/dev/case_studies/run_cases.py` (12 cases through the real API) |
| CLI | `local_runner.main(argv)` |

"Execution planning" amounts to three things, all read from the signed MAP: **which stages** (`request.stages`,
default the full `CAMPAIGN_STAGES`), **what each stage does** (`plan_stage` → kind, studies, skip reason), and
**its limits** (`_limits` → budget and round cap, with the source recorded in the stage notes: "set at the start" /
"the signed MAP" / "the runner's default (the MAP plans none)").

### 12.4 Job creation, retry, checkpointing, recovery

- **Job creation**: `prepare_round_job` (simulate), `prepare_vpc_jobs` (population), `plan_jobs` (one PI job per
  start), `package_activities.prepare_s6_jobs` / `prepare_project_jobs` / the S7 re-run jobs.
- **Retry**: there is **no automatic engine retry**. Temporal maps all three engine error classes to
  **non-retryable** application errors; the local path converts a stage exception into a `FAILED` outcome. The retry
  that exists is a **human, signed** one: `resolve_escalation(action="retry")`.
- **Checkpointing**: per stage. `_persist` writes the finished stage's evidence where S7 reads it, "even across a
  pause for a signature"; the `resume` blob records the original request, the current CPF, the stages completed and
  the escalated stage. **There is no within-stage checkpoint** — a stopped fit cannot be continued, by design.
- **Memoisation**: `MemoEngine` caches engine runs per `(engine identity, image digest)` under the tenant's `memo/`
  directory. **S7 re-runs are deliberately excluded**, so the reproducibility check is never answered from cache.
- **Crash recovery**: `interrupt_orphaned_campaigns` marks abandoned campaigns under an exclusive lock.

### 12.5 Adaptive behaviour — precisely what exists

**The only adaptive decision in the loop is: which permitted action to take next. In the running product that
decision is made deterministically, by taking the first not-yet-tried action in the ruleset's order.**

The chain, with its three hard constraints:

1. **`diagnose_round`** (`campaign_activities.py:1022-1138`) builds, per *gated* study, a `StudyResidual` carrying
   route, dose, and the AUC / Cmax / tmax / t½ ratios plus early-phase and Vss flags; and, on the post-fit pass, a
   `FitSignals` carrying `at_bound`, `correlated_pairs` and `starts_agreement`. It calls
   `pbpk_domain.diagnostics.diagnose` with the stage's permitted candidates. Its docstring is explicit:
   *"With no MAP, or no rule matching, the round escalates rather than inventing an action."*
2. **The ruleset is data, and it is a closed set.** `rulesets/diag_rules.yaml` (`id: diag-rules`, `version: "0.7"`,
   `status: UNVERIFIED`, **locked**) — header, verbatim: *"deterministic mapping from a round's evidence to a cause
   and an ordered list of permitted actions. The strategist agent (T-15) chooses among the permitted actions and
   writes the rationale; **it may not add actions outside this set**."* It contains 5 thresholds and **20 rules** —
   17 of type `fit`/`branch` and 3 of type `escalate`:

   | id | cause | type |
   |---|---|---|
   | `clearance` | Systemic clearance mis-specified | fit |
   | `metabolite_clearance` | Metabolite elimination mis-specified | fit |
   | `metabolite_formation` | Metabolite formation mis-specified | fit |
   | `distribution` | Distribution volume mis-specified | fit |
   | `permeability_limited` | Permeability-limited tissue distribution | fit |
   | `absorption_too_fast` / `absorption_too_slow` | Oral absorption rate | fit |
   | `release_too_slow` / `release_too_fast` | In-vivo release vs the in-vitro fit | fit |
   | `bioavailability_solubility` / `bioavailability_firstpass` | Low oral bioavailability | fit |
   | `saturable_elimination` | Saturable elimination or first pass | fit |
   | `enterohepatic_recycling` | EHC | fit |
   | `fed_solubility` | Fed-state solubility | fit |
   | `non_identifiable_pair` | Two parameters cannot be told apart | fit (`fix_and_refit`) |
   | `multiple_optima` | The optimiser's starts disagree | fit (`switch_algorithm DEoptim`) |
   | `exposure_fallback` | Exposure off with no specific diagnosis | fit, **`fallback: true`** — fires only when no other rule's evidence is present |
   | `time_dependent_clearance` | Auto-induction / TDI | **escalate** |
   | `gastric_emptying` | Gastric emptying / meal template | **escalate** |
   | `parameter_at_bound` | A fitted parameter sits at its bound | **escalate** |

   The whole action vocabulary is `fit <token>`, `branch <token>`, `switch <enzyme>.mm`,
   `switch_algorithm DEoptim`, `fix_and_refit <pair>`. Thresholds: `ratio_high 1.25`, `ratio_low 0.8`,
   `dose_norm_auc_rel 0.25`, `starts_agreement_min 0.5`, `exposure_fallback_fold 1.5`.
3. **`choose_action`** (`campaign_activities.py:1139-1159`) calls `modeler_agents.strategist.decide(...)` **with no
   `decider` and no `log_step`**. `decide` (`strategist.py:104-143`) therefore short-circuits:
   `available_actions(ctx)[0]` — the first permitted action not yet tried — with `source="fallback"`. The comment in
   `campaign_activities.py:1143-1148` says so plainly: *"with no per-tenant model configured it returns the first
   not-yet-tried permitted action (the deterministic path the workflow uses today). Enabling the LLM strategist means
   passing `decider=strategist.llm_decider(make_llm(policy))` and a `log_step` … — both land when per-tenant agents and
   that table are wired."* **`llm_decider` has no caller outside its own test.**

**A fourth constraint, and the sharpest one: three of the five action verbs are chosen but never carried out.**

The ruleset's action vocabulary is `fit` · `branch` · `switch` · `switch_algorithm` · `fix_and_refit` (§12.5 item 2).
Only the first and the last change anything:

```python
FIT_OPS = ("fit", "fix_and_refit")                                  # campaign_activities.py:222
needs_fit = bool(ctx.pending_action and ctx.pending_action.split(" ", 1)[0] in FIT_OPS)   # :439
```

`needs_fit` is the only consumer of the chosen action in `build_round_snapshot`. Verified at this commit:
`pending_action` is read in exactly ten places across `local_runner.py`, `campaign.py` and `campaign_activities.py`
(`grep`), and **none of them applies a `branch`, a `switch` or a `switch_algorithm` to the CPF, the snapshot or the
fit spec**. Concretely:

| Action | What the ruleset intends | What the round does |
|---|---|---|
| `fit <token>` | fit those parameters | **runs** — `_build_fit_request` → `build_fit_spec` → N starts |
| `fix_and_refit <a>\|<b>` | fix the more reliable member at its signed value, refit the rest | **runs** — `_stage_fits` replays it, `choose_fixed` decides, the fixed value is written into the round's CPF |
| `branch dist.partition_method` | **compare PK-Sim's partition-coefficient method** | `needs_fit` is false → the snapshot is rebuilt from **the same CPF** → the engine simulates **the same model** → the same verdict. The round is consumed, the action is appended to `actions_tried`, and the next round's diagnosis sees one fewer permitted action |
| `branch dist.permeability_method` | compare the permeability method | same |
| `switch <enzyme>.mm` | switch a pathway to Michaelis–Menten kinetics | same |
| `switch_algorithm DEoptim` | re-run the fit with differential evolution | same — `build_fit_spec`'s `algorithm` argument is only ever its default (`"BOBYQA"`); no caller passes another value |

**Consequences, stated plainly.** S1's two branches are the *only* structural comparison MS-01 plans, and neither can
happen. `multiple_optima` → `switch_algorithm DEoptim` is the ruleset's answer to disagreeing optimiser starts, and it
re-runs BOBYQA instead. A round spent on one of these looks, in the record, like a round that was tried and did not
help — the change ledger records `round N: branch dist.partition_method`, the CPF hash before and after are identical,
and nothing says the action was not executed. This is **B14** in §25.2.

**Two further signs that the ruleset was written expecting these to run.** `diagnostics._action_valid`
(`diagnostics.py:221-230`) validates **all five** verbs — it resolves a `branch` against the stage's branches and a
`switch` against the stage's Km/Vmax candidates, work that only makes sense if the action is then carried out. And the
`multiple_optima` rule's own comment beside its action reads *"`{op: switch_algorithm, target: "DEoptim"}`  # one
round; if unchanged the next round escalates"* — the author expected the algorithm change to alter the result and
wrote the escalation as what happens when it does not. Today it is always unchanged, so that rule's path to
escalation is the only path it has.

**The project knows.** The fitting-strategist inputs list it as gap **G14**: *"Campaign actions | only `fit` and
`fix_and_refit` executed; branch, switch and switch_algorithm are chosen but not run"*
(`docs/research/fitting-strategist/2026-12-11-brainstorm-inputs.md:197`), and the design's first stated reason the
loop is stuck is *"Only parameter fits run. S2 can only fit a parameter: the structure-change actions are chosen but
never carried out, and the round re-simulates the unchanged model."* FS-14 ("Structure variants, and every chosen
action runs") is approved and waiting on FS-13.

**Two related literals, same place.** `FIT_EVALUATIONS_PER_START = 40` (`campaign_activities.py:69`) sizes the
multistart budget, while `build_fit_spec`'s `max_evaluations` defaults to **200** — so the planner budgets 40
evaluations per start and the engine is told it may spend 200. Gap **G17** records exactly this ("the multi-start is
sized for 40 evaluations against 200 in the spec"), together with "always BOBYQA".


**Other data-dependent decisions** (all deterministic): gate pass/fail; escalate-vs-act; whether to judge the pre-fit
or post-fit simulation; the VPC gate; the non-identifiable-pair decision (which member to fix — and it **escalates
rather than guess** when neither source is more reliable); whether to keep a joint-fit estimate; the no-regression
remedy; the S5 feedback options offered; budgets and round caps; fit parallelism; memo reuse.

**Hard-coded, not adaptive:** the stage order and kinds, a 1 800 s default stage budget, 4 rounds,
`FIT_SECONDS_PER_SIM = 0.506`, the escalation option sets, VPC 100 individuals and ≥ 80 % coverage, the retry policy,
one "learn" cycle per class, and the 1e-6 reproduction tolerance.

### 12.6 Stopping criteria and approvals

| Stop | Trigger | What happens |
|---|---|---|
| `PASSED` | the acceptance gate passes (and the VPC gate at S1/S2) | the stage ends; the CPF carries forward |
| `SKIPPED` | no study trains the stage | **a documented limitation in the stage's findings, never a silent pass** |
| `ESCALATED` | `budget_exhausted` · `rounds_exhausted` · `no_permitted_action` · `vpc_coverage_below_80` · `internal_validation_failed` · `external_validation_failed` · `regression` · `joint_refinement_failed` · `stage_failed` · `package_not_reproducible` | the resume blob is written; the owner chooses **retry / accept_best / abort**, and **every option requires a signature** |
| `AWAITING_SIGNATURE` | S4/S5 passed and S6 is next | the campaign pauses for the signed evaluation (MS-01 §4 S6, D5) |
| `COMPLETED` | every planned stage finished | **Note:** the local path flushes `COMPLETED` *before* any final-CPF acceptance signature exists; the Temporal twin awaits it in-workflow. "COMPLETED" on the monitor does not mean the final CPF was accepted |

### 12.7 How new findings alter subsequent activities — and the limits of that

Four mechanisms exist, and all four are bounded:

1. **Within a stage**: the diagnosis of round *n* sets the action of round *n+1*. Bounded by the ruleset, the stage's
   candidates, the CPF's fit policy, and the round cap.
2. **Across stages, backwards**: the **no-regression gate** re-judges earlier passed stages when a later fit changes
   the CPF; the remedy tried first is one joint fit (SJ) over the stages up to that point.
3. **Across stages, forwards**: `SJ` refines what S1–S3 and SM fitted, with S1-fitted parameters **clamped to their
   S1 95 % confidence interval** as a compensation guard, and the joint estimate kept only if every internal study
   passes and the GMFE agreement does not worsen. The derived MAP it writes is placed *beside*, never over, the signed
   one.
4. **After external validation fails**: the S5 **feedback cycle** (MS-01 v1.2, UNVERIFIED) offers the owner a signed
   choice of *limitation and continue* / *learn* / *new evidence* / *stop*, with code-enforced guardrails
   (`check_learn`, `check_evidence`) and a cap of one learn cycle per study class. A chosen cycle re-runs the campaign
   as cycle 2, 3 … so its rounds never overwrite an earlier cycle's artifacts.

**What does not exist:** branching on competing hypotheses, backtracking to an earlier CPF to try a different path,
re-planning the stage sequence, running two candidate model structures in parallel and choosing between them, or any
amendment of the signed MAP without a human signature.

### 12.8 Temporal — built, a strict subset, not deployed

`MODELER_EXECUTION_BACKEND` defaults to `local` and `deploy/server/_env.sh` sets `local`; the API's only seam returns
`LocalCampaignRunner`, and the Temporal path answers 503 unless explicitly configured. Six workflows and 18 activities
are registered, but the Temporal campaign **hard-SKIPs SJ, S6 and S7** with the finding *"is not wired in the Temporal
workflow yet; run it with the single-node runner"*, and also lacks the no-regression gate, the S5 feedback cycles,
the S4/S5→S6 signature gate and engine memoisation. Conversely, only Temporal awaits the **final-CPF acceptance
signature** inside the workflow. Two Temporal-only workflows (`PopulationRunWorkflow`, `ReviewGateWorkflow`) and
`identifiability_activities.py` have no caller outside tests.

**One security note on the Temporal escalation path, verified in this inspection.** `POST …/escalation:decide` and
`POST …/deviations` (`services/api/src/modeler_api/escalations.py:139-182`) take **no `CurrentPrincipal` dependency
at all**; they read the tenant from an `x_tenant_id` header that is never used, take `signer_id`, `printed_name`,
**`password`** and `second_factor` from the request body, and **never call `record_signature`** — so a signature taken
there enters neither audit chain nor the Part 11 table (contrast the local twin at `:270`). They are neutralised in
practice because `get_verifier()` always raises 503 and `get_signaler` 503s without Temporal, but **they are published
in the OpenAPI contract advertising a password field**, and they contradict the project's own rule that a password
never appears in a request. They should be deleted from the contract or rebuilt on the token path before any Temporal
deployment.

---

## 13. Agent inventory and interaction architecture

### 13.1 The single design rule, and how it is enforced

**Agents propose; code and people decide.** This is stated as architectural assumption A5
(`docs/ARCHITECTURE_PACK.md`: "LLM agents *propose*; they never write a number into a locked model or a report table
without deterministic provenance and a human accept action — non-negotiable for submission-grade work") and it is
enforced mechanically in three ways:

1. **Layer boundary.** `modeler_agents` sits at **L4** and may hold "the LLM edge only"; it may not hold deterministic
   rules others need. `modeler_intake` (L2) **may not call an LLM** at all. The API reaches the agents through exactly
   one seam module, `modeler_api.agent_jobs`.
2. **Structured output through a validating tool.** Every agent runs `llm.run_tool_loop`
   (`services/agents/src/modeler_agents/llm.py:867-1016`): the model's *only* way to answer is a `submit_*`/`propose_*`
   tool whose handler runs deterministic checks and **returns the problems straight back to the model** rather than
   accepting a bad answer. Rails: a turn cap, a two-turns-left submit reminder, a repeated-call stop at
   `REPEAT_LIMIT = 5`, context fitting, and a conversation restart on a model switch.
3. **Numbers come from cells, not from the model.** The sharpest example is the table mapper: it sees a **redacted**
   table in which every body digit is replaced by `#`, returns a `MappingSpec` describing *where* the values are, and
   **`_typed_numbers` refuses any number the model typed**. Even its refusal messages are re-redacted before being
   shown to it. The prose extractor returns *code's reading* of a paragraph, never the model's arguments.

### 13.2 The 22 LLM agents

Legend: **blocking** = nothing downstream happens without a person; **review** = stored as a candidate a person
accepts or excludes; **advisory** = recorded for the record.

| # | Agent | Module : symbol | Prompt | Output | Deterministic validation | Human |
|---|---|---|---|---|---|---|
| 1 | **A1 Proposal intake** | `proposal_intake.py:480` | `SYSTEM_PROMPT:95` | `propose_field`, `propose_implied`, `draft_risk_assessment` | field exists · value fits its type · quote verbatim on the cited page · field not person-locked | **blocking** |
| 2 | **A2 Literature parameters** | `evidence_agent.py:327`, `:369` | `SYSTEM_PROMPT:46` | `propose_value`, `mark_not_found`, `request_full_text` | `UNKNOWN_REQUIREMENT` · `WRONG_TARGET` · `UNKNOWN_PAGE` · `INVALID_CITATION` (quote verbatim) · `MISFILED` | review (D-27) |
| 3 | **A3 Observed data** | `observed_data_agent.py:171` | `SYSTEM_PROMPT:26` | `propose_profile`, `propose_pk_table` | each row's quote must contain its time **and** its value | review; a figure-only study goes to human digitisation |
| 4 | **A4 Document reader** | `document_reader.py:544` | `SYSTEM_PROMPT:58` | 7 propose tools (study facts, profile, PK table, dissolution, link, composition, digitisation) | quote on its page, stating the number and unit; **the dose is converted by code** | **blocking** |
| 5 | **A4 Table mapper** | `table_mapper.py:164` | `SYSTEM_PROMPT:37` + `PROMPT_SHA256:60` | a `MappingSpec` v2 | `validate_spec` over the real grid; **every body digit redacted before the model sees it**; `_typed_numbers` refuses a typed number | review (cache proposal) |
| 6 | **A4 Prose facts** | `prose_extractor.py:125` | `SYSTEM_PROMPT:31` | `state_fact` | quote in the paragraph; one number of its class in one clause; **returns code's reading** | review |
| 7 | **A4 Sheet triage** | `sheet_triage.py:56` | `SYSTEM_PROMPT:19` | `classify_sheet` | the quote is checked against the cited cell | review |
| 8 | **A4 Sheet reader** | `sheet_reader.py:286` | `SYSTEM_PROMPT:42` | `propose_reading`, `read_rows` | `check_reading`, `_unquoted_changes`, a dry run through `review_proposal` | **blocking** |
| 9 | **A4 Delivery pass** | `delivery_pass.py:336` | `SYSTEM_PROMPT:42` | `propose_facts`, `propose_link` | `check_value`, `tokens_in` | review |
| 10 | **A5 Planning** | `planning_agent.py:132` | `SYSTEM_PROMPT:21` | `explain`, `propose_role`, `propose_fit` | unknown target refused; **a `userLocked` placement is untouchable**; any proposal introducing a new MS-01 error is `"REFUSED by the MS-01 rules"` | **blocking** (diff view) |
| 11 | **A6 Question card** | `dataroom/stages.py:499` | `QUESTION_SYSTEM:382` | `QuestionCard` | schema-accepted; a regulator the files do not name is cleared | **blocking** |
| 12 | **A7 Triage** | `dataroom/stages.py:139` | `TRIAGE_SYSTEM:566` | `FileTriage` | the path must match; a file whose text states design + subjects + dose is **forced** to `used` | review |
| 13 | **A8 Extraction / checklist reader** | `dataroom/checklist_reader.py` | `READ_SYSTEM:139` + 3 more; `READ_PROMPT_VERSION "read-3"` | `submit_items` / `submit_types` / `submit_open` / `submit_tables` | `check_fact`, `read_table`; one re-ask then `unreadable`; **a value seen then denied becomes `unreadable`, never absent** | review |
| 14 | **A8 second reading** | `checklist_reader.second_reading` | `SECOND_HEAD:252`, reverse order, re-worded | the required items again | `same_value`; **on disagreement neither value becomes a fact** (`readings_disagree`) | review |
| 15 | **A9 Table check** | `dataroom/stages.py:31` | `CHECK_SYSTEM:754` | `{tables:[{table, ok, issue}]}` | **shape only** (`lambda a: []`) — findings are free text | advisory |
| 16 | **A10 Writer** | `dataroom/stages.py:130` | `WRITE_SYSTEM:853` | `{findings, requests}` | `_numbers_ok`: **every digit it writes must appear in the material**; offending entries are dropped at save | advisory |
| 17 | **Compound slot** | `slots/compound.py:512` | `_SYSTEM:421`; `PROMPT_VERSION`, `RULE_VERSION` | `CompoundAnswer` → `SlotCandidate` | slot exists · the quote is a checked fact of that file · the value is in the quote · misread checks; **MW and dose are computed by code** | review |
| 18 | **ADME slot** | `slots/adme.py:287` | `_SYSTEM:237`; `RULE_VERSION "elimination-scenarios-0.1 (owner approved 2026-12-08; UNVERIFIED)"` | `AdmeAnswer`, `ScenarioCandidate` | five numbered rules in code: fractions in the quote and in [0,1]; at most one "remainder", **computed by code**; sum to 1 within tolerance; a metabolic pathway names its enzyme; "not metabolised" stays so | review |
| 19 | **Administration slot** | `slots/administration.py:263` | `_SYSTEM:212` | `AdministrationAnswer` | route ∈ the study's routes and its quote says so; IV must say bolus **or** infusion; times need a unit; "once/twice daily" → 24 h / 12 h and no other frequency word is read as a number | review |
| 20 | **Events slot** | `slots/events.py:358` | `_SYSTEM:308` | `EventsAnswer` | no event invented; the meal kind is restricted to **harvested** PK-Sim templates; the sign of a relative time must match the quote's wording | review |
| 21 | **Population slot** | `slots/population.py:392` | `_SYSTEM:341` | `PopulationAnswer` | species must be Human; population ∈ the harvested human populations; a one-subject listing row is refused as a population quote | review |
| 22 | **Public lookup** | `slots/public_lookup.py:344` | `_SYSTEM:186` | `PublicAnswer(s)` | the page was read in this lookup and has a URL/DOI; the compound is named; the quote is verbatim; the unit converts; a pKa needs its type, a solubility its pH, an fu its species and bound/unbound sense | feeds the verifier |

**The verifier is code, not an agent.** `slots/verify.py` converts both values to the slot's storage unit, checks the
registry's physical bounds, and compares by the catalogue's own tolerance → `matched` / `differs` (showing **both**
values and **both** sources) / `not_found` / `not_checked`. Its own note: *"The tolerances are the catalog's, science
content (UNVERIFIED, owner approval); nothing here sets one."*

**Plus the strategist** (§12.5) — the only agent inside the campaign loop, and deterministic in production.

**Generation 1, present but NOT WIRED:** `parameter_curation.py` (F-501), `literature.py` (the MCP research agent, which
depends on self-hosted MCP servers nothing launches), `mcp_servers.py`, `providers.py`.

**Code-only "agents" (no LLM):** `compound_sources.py` reads PubChem / openFDA / ChEMBL and proposes values through
the *same* checks and grading as A2 — its docstring opens "No AI".

### 13.3 Agent interactions

```mermaid
flowchart TB
  subgraph HUM["People — the only writers of record"]
    OWN["Project owner"]
    MIDD["MIDD lead (modeler-reviewer)"]
  end

  subgraph P1["P1 · Start / brief"]
    A1["A1 Proposal intake<br/>propose_field · propose_implied · draft_risk_assessment<br/>BLOCKING"]
  end

  subgraph P2["P2 · Evidence"]
    A2["A2 Literature parameters<br/>Europe PMC, open access only"]
    A3["A3 Observed data"]
    CS["compound_sources — NO AI<br/>PubChem · openFDA · ChEMBL"]
    PL["Public lookup<br/>web search + Europe PMC"]
  end

  subgraph P3["P3 · Data room — a fixed stage order, not a conversation"]
    direction LR
    A7["A7 Triage"] --> A8["A8 Extraction<br/>checklist reader"]
    A8 --> A8B["A8b SECOND READING<br/>a different model, reverse order"]
    A8B --> A9["A9 Table check<br/>advisory, free text"]
    A9 --> A10["A10 Writer<br/>every digit must appear in the material"]
    A6["A6 Question card<br/>BLOCKING"]
    TM["A4 Table mapper<br/>sees a REDACTED table"]
    PE["A4 Prose facts"]
    DR["A4 Document reader"]
    ST["A4 Sheet triage"] --> SR["A4 Sheet reader"]
    DP["A4 Delivery pass"]
  end

  subgraph P4["P4 · Slot agents (T14–T16, T39–T41)"]
    SC["Compound"]
    SA["ADME"]
    SAD["Administration"]
    SE["Events"]
    SP["Population"]
  end

  VER{{"VERIFIER — CODE, not an agent<br/>slots/verify.py<br/>matched / differs (both values, both sources) /<br/>not_found / not_checked"}}
  SC --> VER
  SA --> VER
  SAD --> VER
  SE --> VER
  SP --> VER
  PL --> VER

  subgraph P5["P5 · Plan"]
    A5["A5 Planning<br/>propose_role · propose_fit<br/>userLocked is UNTOUCHABLE<br/>a new MS-01 error = REFUSED"]
  end

  subgraph P6["P6 · Campaign"]
    STR["Strategist<br/>chooses among PERMITTED actions only<br/>PRODUCTION: no decider -> first untried action<br/>llm_decider has NO production caller"]
  end

  LOOP["llm.run_tool_loop<br/>the model answers ONLY via a submit_* tool<br/>whose handler validates and returns problems back"]
  A1 -.-> LOOP
  A2 -.-> LOOP
  A6 -.-> LOOP
  A8 -.-> LOOP
  TM -.-> LOOP
  A5 -.-> LOOP
  SC -.-> LOOP

  CAND[("Candidates / proposals<br/>never the record")]
  A1 --> CAND
  A2 --> CAND
  A3 --> CAND
  CS --> CAND
  TM --> CAND
  PE --> CAND
  DR --> CAND
  SR --> CAND
  DP --> CAND
  A6 --> CAND
  VER --> CAND
  A5 --> CAND

  CAND ==> OWN
  OWN ==>|accepts / picks / excludes,<br/>each with a reason| CPF[("CPF · evidence register ·<br/>room decisions — THE RECORD")]
  CPF ==> MIDD
  MIDD ==>|SIGNS the MAP (step-up)| MAP[("Signed MAP")]
  MAP ==> STR
  STR -->|action_id from the permitted set| ENG[("engine job")]

  LEDGER[("agent_runs/<run_id>/run.json + steps.jsonl<br/>EVERY model turn, tool call, tool result,<br/>refusal, model switch, restart, provider failure")]
  LOOP -.-> LEDGER
  STR -.->|"NOT LOGGED — no log_step is passed (§25.2)"| LEDGER

  NOTE["Agents may NOT write: the CPF, a ruleset, a userLocked choice,<br/>or the MAP. Only a person's accept, or an engine estimate, writes the CPF."]
```

### 13.4 LLM providers and models

**Three real client implementations** (`services/agents/src/modeler_agents/`):

| Client | Module | SDK / endpoint | Models registered |
|---|---|---|---|
| Anthropic first-party | `claude.py:278 ClaudeAPIChat` | `anthropic.Anthropic`, `beta.messages.create` | `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` |
| Amazon Bedrock | `claude.py:243 ClaudeBedrockChat` | `AnthropicBedrock` | `anthropic.claude-opus-5-5` etc. |
| Any OpenAI-compatible endpoint | `llm.py:161 OpenAICompatChat` | HTTP | LiteLLM → Ollama `qwen-coder`; GroqCloud `openai/gpt-oss-120b`; NVIDIA `nemotron-3-ultra-550b-a55b`; a generic `openai_compat`. **`gemini` is explicitly refused** |

Claude-specific features in use: four prompt-cache breakpoints, an effort setting, native content blocks returned
unchanged, and a server-side refusal fallback (non-Haiku only). Resilience: `FallbackChat` plus a process-wide
`ModelHealth` rest table keyed by failure kind. **Spend control**: `spend.py:109 guard_paid` raises
`BudgetCapReached` **before** a call — $10 per run, $90 per month, paid models only.

**Every test mocks the provider.** `evals/scripted.py:21 Scripted` replays tool calls and records what the model was
shown; the Claude SDKs are driven through `httpx.MockTransport`. **No test hits a live provider.**

Which models actually ran, from the validation log: NVIDIA Nemotron Ultra and GroqCloud `gpt-oss-120b` (2026-11-28),
`claude-opus-5-5` with a `claude-sonnet-5-5` fallback (2026-12-07, the Mac), `anthropic/claude-sonnet-5-5`
(2026-12-09, the server), and `qwen-coder` behind LiteLLM (2026-12-11).

### 13.5 Agent authority — propose only, everywhere, with the enforcement cited

| Resource | Can an agent write it? | Enforcement |
|---|---|---|
| **The action taken in a round** | Only a *choice* among permitted actions | `strategist.decide` rejects anything outside `available_actions` and falls back; the rejection is logged as `"rejected"`; advisory bounds are re-cleaned and re-validated against the CPF's fit policy |
| **The CPF** | **No agent writes it.** Writes come only from an engine estimate (`_apply_round_fit`) or a signed human decision (`feedback.new_evidence_cpf`) | Slot agents only `put_slot_candidates` — the module says: *"nothing here writes the CPF: a person's choice does"* |
| **The MAP** | Only `feedback.learn_map`, reachable **solely** from `resolve_escalation(action="learn")` after `check_learn` passes, with a signature | `local_runner.py:1317-1416` |
| **A ruleset** | **Never** — YAML data, SME-governed, hash-locked | `test_locked_files.py` |
| **The model plan** | Proposals only; `userLocked` is untouchable; a proposal creating a new MS-01 error is refused | `planning_agent.py:82, 86, 104` |
| **The evidence register** | Proposals stored as `PROPOSED`; a literature value for a product-specific CPF id is **refused at write time**, stored `REJECTED`, unacceptable and unreopenable | `evidence_register.propose:90-112` |
| **A number anywhere** | No — agents cite positions, code reads cells | §13.1 item 3 |

### 13.6 Agent run records

`run.RunStore` → `run_store.FileRunStore`, laid out as
`<root>/<tenant>/agent_runs/<run_id>/{run.json, steps.jsonl}`, written atomically and under a file lock.
`run.json` carries run id, tenant, project, agent, who started it, provider, model, campaign id, budget, status,
timestamps, input and output tokens, cost, a summary and the proposals. `steps.jsonl` logs **every model turn
including each tool call's arguments, every tool result including refusals, model switches, conversation restarts,
context fitting and provider failures**. The Data room additionally records authorship per value and audit entries
(`dataroom.run.start` / `.resume`), and annotates a check performed by the same model that wrote the extraction.

**`[DOC≠CODE]` The one hole: the campaign's strategist step is recorded nowhere.** `strategist.py:9-10` claims
"every proposal and rejection is handed to `log_step` for the append-only `agent_runs`/`agent_steps` ledger", but
`choose_action` passes no `log_step`. Since the production path is also the deterministic fallback, what goes
unrecorded today is *which* permitted action was taken and why — recoverable only from the stage notes and the change
ledger, not from the agent ledger.

### 13.7 Overlapping, missing and uncontrolled behaviour

| Observation | Detail |
|---|---|
| **Overlap** | Four separate agents can read a value out of a document: the document reader, the prose extractor, the checklist reader (A8) and the sheet reader. They are separated by *input shape* (pages / paragraphs / checklist parts / spreadsheet grids) rather than by responsibility, and their outputs land in different stores (Inputs evidence vs the room's facts) |
| **Missing** | No agent reasons about **mechanism** or **hypothesis** (§19); none proposes a *stage plan*; none reviews a finished model; the strategist cannot propose a parameter outside the stage's candidate list |
| **Uncontrolled behaviour — one** | **A9 (table check) is validated on shape only** (`lambda a: []`): its free-text issue strings are stored unchecked. This contradicts the room's own docstring, "the model never types a value into the room", which holds for A6, A7, A8 and A10 but not A9. The findings are advisory and sit on the room for a person, which bounds the harm |
| **Genuinely adaptive agents** | **None.** Every agent is a bounded, validated, single-purpose tool call (or a short tool loop with a turn cap). No agent plans, no agent calls another, and no agent has memory across runs beyond the stored record |

---

## 14. Scientific knowledge and evidence infrastructure

### 14.1 What exists

| Capability | Status | Implementation |
|---|---|---|
| Literature retrieval | **IMPLEMENTED** | `services/agents/src/modeler_agents/sources.py` — Europe PMC search (PubMed, PMC and preprints with abstracts) and the full text of **open-access** articles as JATS XML, turned into text **with tables kept as rows so a quote of a table row can be checked**. "Only what the API returns is used: a paper that is not open access becomes an access request for a person, **never an unofficial copy**" |
| Structured public sources | **IMPLEMENTED, read by code with no AI** | `structured_sources.py` — PubChem PUG REST (computed properties) and PUG-View (the experimental properties PubChem cites, each with its reference), openFDA drug labelling (§12.3 Pharmacokinetics as the label states it), ChEMBL (ChemAxon's most acidic and most basic pKa). The owner's constraint, recorded in the docstring: "sources accepted by regulators or peer-reviewed, none that needs a licence" |
| Web search | **IMPLEMENTED** | `web_search.py` — Ollama's cloud search API as a tool the model may call (D-16, D-09). Inside the pipeline agents use `search_tool`, where **every result page is stored as a document first**, so a value the agent proposes is quoted from a stored page and checked verbatim like any other source |
| Answer caching | **IMPLEMENTED** | `public_cache.py` — one platform-wide cache under the sources' HTTP clients, per-source TTL and rate limit (D4, R8) |
| Evidence register | **IMPLEMENTED** | `modeler_project/evidence_register.py` — each item is an EVIDENCE artifact, a new version per decision; conflicts and coverage are **computed when read**, so they always reflect the current state; the phase register is a snapshot of the accepted items whose staleness is computed from theirs |
| Evidence grading | **IMPLEMENTED (science UNVERIFIED)** | `evidence_grading.yaml` v0.1 — A–D, first matching rule wins; "a prediction never outgrades a measurement"; the test system is part of the grade |
| Provenance per value | **IMPLEMENTED** | `Provenance` on every CPF record, with `evidence` naming the accepted item `id@version` |
| Document versioning and withdrawal | **IMPLEMENTED** | `documents.py` — who added each file, what it relates to, what the project took from it, withdraw and restore with a reason; **a withdrawn document is no longer a source** |
| Citation generation | **IMPLEMENTED** | every proposal carries a quote, a page or cell, and the document id; the MAR resolves every number from an `Evidence` set with per-value source provenance |
| Contradictory-evidence handling | **IMPLEMENTED** | conflicts computed on read; the source-selection rule D-32 (within 10 % keep one value with all its sources; within 2-fold the best source; beyond that a person chooses; **never averaged**); the Data room's "Pick one" with a recorded reason; and, in the reading layer, two independent readings where **disagreement makes neither value a fact** |
| Snapshotting external evidence | **IMPLEMENTED** | A2 and A3 read the project's own library first and store only open-access full text, recording each paper's provenance; search results become stored documents before any value is quoted |
| **Vector database / RAG** | **NOT FOUND** | There is no embedding model, no vector store and no retrieval-augmented generation anywhere. Retrieval is keyword search over Europe PMC plus a keyword search over the project's own document library |
| **Scientific knowledge base / ontology** | **NOT FOUND** | The nearest things are the *parameter registry* (a controlled vocabulary of 51 rules / 104 characterized ids) and the *mechanism catalogue schema*, which has **zero entries** |

### 14.2 Can agents retrieve new evidence during model development?

**No — not during a campaign.** Evidence retrieval belongs to P2 and P3, before the MAP is signed. Inside the run the
only agent touchpoint is the strategist, which has no retrieval tool. The one path by which new evidence can enter a
running campaign is the S5 feedback cycle's **"new evidence"** option, and it is a *signed human decision* with
`check_evidence` guardrails, not an agent action.

### 14.3 Can retrieved literature parameters become valid engine inputs?

**Yes, through a controlled funnel, with several refusal points:**

```
a paper / label / database record
  → the page is STORED as a document (so the quote can be re-checked)
  → an agent proposes {target CPF id, value, unit, quote, page, conditions}
  → code checks: the requirement exists · the target is known · the page exists ·
    the quote is VERBATIM · the number is actually stated · misfiling rules
    (a % bound filed as fu, an fe filed as the GFR fraction, a sentence filed as a value → refused or converted)
  → code converts the unit into the CPF's storage unit (an unrecognised unit RAISES)
  → code grades the evidence A–D
  → the registry decides placement: `refused` ids are kept out of the CPF with their reason
  → a person accepts, or excludes with a reason (D-27)
  → the CPF carries the value with its ValueOrigin Source/Method, constrained to the harvested enums
  → S0 refuses to start if a pathway the CPF names cannot be placed in the model
```

A value for a **product-specific** CPF id coming from the literature is **refused at write time**, stored `REJECTED`,
and cannot be accepted or reopened.

### 14.4 Safeguards against unsupported claims and parameter hallucination

| Safeguard | Where |
|---|---|
| The model never types a number — it cites a position, code reads the cell | `table_mapper` (digits redacted), `prose_extractor` (returns code's reading), `sheet_reader`, the slot agents |
| Every quote is verified **verbatim** against the stored page or cell | `modeler_intake.citations`, `extract.check_fact`, `check_value` |
| Misfiling rules refuse a value filed under the wrong parameter | `evidence.file_check` |
| An unrecognised unit raises rather than passing through | `units.py`, `parameter_units.py` |
| A PK-Sim name that was not harvested cannot be used | `NoEngineBindingError`, `ParameterPathError`, `BindingError`, `FormulationError`, `ScenarioBuildError` |
| A second, independently-worded reading; **disagreement blocks the fact** | `checklist_reader.second_reading` |
| A value seen and then denied becomes `unreadable`, never silently absent | `checklist_reader` |
| Every digit a writer agent emits must appear in the material | `stages._numbers_ok` |
| The report refuses to render if prose contains a number with no evidence token | `report/mar.render_markdown(strict=True)` |
| A verdict on non-real data cannot be signed | `data_origin.signature_refusal` |
| A spend cap stops a run before the call | `spend.guard_paid` |

### 14.5 Data-protection posture

Client files are classified for which providers and regions they may be sent to
(`modeler_project/data_permissions.py`); the public cache stores no request text in plain and **never sends client
data**; `dataroom/detectors.py` flags personal data in a delivery (names, phone, social-security, passport, medical
record) and names simulators a client's document mentions; the repository's secret scan treats a dotted CPF id as not
a secret; and `.gitignore` excludes every secrets file, with the note "Agent provider keys (D-16): never in the
repository".

---

## 15. Scientific quality and regulatory governance

### 15.1 Control-by-control, demonstrated versus aspirational

The specification asks which controls **prevent** nine specific failures. Answered from code:

| # | Failure to prevent | Verdict | Evidence |
|---|---|---|---|
| 1 | **Arbitrary modification of fixed parameters** | **DEMONSTRATED** | `ParameterStatus.FIXED` is never fitted; `_fittable_candidates` drops anything the CPF's fit policy does not allow; D-36 refuses a start whose CPF departs from the signed MAP's parameter table; a `userLocked` plan choice is untouchable by an agent |
| 2 | **Scientifically unsupported bounds** | **PARTIALLY DEMONSTRATED** | Bounds must lie inside the plausibility range, which carries a `source` string; the plan validator refuses inverted or implausible bounds and *acknowledges* bounds wider than MS-01's default; a fit group's `reason` and `split_source` are both required. **But** `fit_bounds.yaml` (which proposes them) is UNVERIFIED **and not locked**, and the `source` string is free text that nothing checks |
| 3 | **Uncontrolled changes to model structure** | **DEMONSTRATED for parameters, N/A for structure** | The model has no editable structure: it is PK-Sim's template, regenerated from the CPF. Structural choices are *branches* (`dist.partition_method`, `dist.permeability_method`), compared and never fitted, and listed in the signed MAP. Anything PK-Sim cannot express is refused at the feasibility gate |
| 4 | **Cross-study parameter inconsistencies** | **DEMONSTRATED by construction** | One CPF value per compound parameter, shared across every simulation in a fit spec; every simulation regenerated from the CPF each round; the no-regression gate re-judges earlier stages when a later fit moves a value |
| 5 | **Validation data leakage** | **DEMONSTRATED** | The split is deterministic and frozen in the MAP **before any fitting**; S4/S5 are `judge_only` rounds that *never* fit; D-15 blinds external study values until the MAP is signed and audits the reveal; the one path that moves a failed external study into fitting (MS-01 §6.6 "learn") is capped at one cycle per class, guardrailed by `check_learn`, and requires a signature. **Note:** the fitting-strategist work has flagged that "learn" conflicts with the owner's rule and may be retired |
| 6 | **Post-hoc modification of acceptance criteria** | **DEMONSTRATED** | D-35: the MAP records the criteria **verbatim** and `MapAcceptance.as_ruleset()` judges the campaign by what was signed, not by the current ruleset file. A stricter internal target is capped so it can never be *looser* than the tier |
| 7 | **Optimising toward a favourable regulatory outcome** | **PARTIALLY DEMONSTRATED** | The fit's objective is purely the residual between prediction and observation; the acceptance gate is separate from the objective; the action set is a closed ruleset; the tier comes from the ICH M15 ratings, and a rating kept against the agent's suggestion must carry the person's reason. **But** nothing prevents a person from choosing a lower model-risk tier, and `allowed_model_risk` deliberately permits any rating between influence and consequence |
| 8 | **Fabricated parameter values or references** | **DEMONSTRATED** | §14.4 — ten independent safeguards, from digit redaction to the report refusing to render an unsourced number |
| 9 | **Silent replacement of native model files** | **DEMONSTRATED** | Inputs are sha256-verified twice; outputs are hashed into the manifest; the bundle manifest hashes every file and is itself hashable and signable; the reproduction check **re-runs on a fresh engine** and compares numeric tables cell by cell at 1e-6; the package zip is released only if that passed; artifact versions are write-once and a rewrite raises |

### 15.2 Everything scientific is UNVERIFIED

This is the single most important governance fact in the repository, and the product states it everywhere.

| Artifact | id @ version | Status |
|---|---|---|
| `rulesets/pbpk_acceptance_criteria.yaml` | `pbpk-acceptance-criteria@2026.3-draft` | **UNVERIFIED** |
| `rulesets/diag_rules.yaml` | `diag-rules@0.7` | **UNVERIFIED** |
| `rulesets/evidence_signals.yaml` | `evidence-signals@0.1` | **UNVERIFIED** |
| `rulesets/dissolution_similarity.yaml` | `dissolution-similarity@2026.1-draft` | **UNVERIFIED** |
| `rulesets/ddi_static_screening.yaml` | `ddi-static-screening@2026.1-draft` | **UNVERIFIED** — and `screen()` *refuses to run* on it |
| `parameters/registry.yaml` | `parameter-registry@1.3` | **UNVERIFIED** |
| `slots/catalog.yaml`, `slots/metadata.yaml` | 0.5 / 0.2 | **UNVERIFIED** |
| `requirements/*.yaml` (6) | e.g. `req-core-small-molecule@2026.1-draft` | **UNVERIFIED** |
| `analysis_templates/*.yaml` (2) | `vbe-crossover@0.2.0-draft`, `ddi-cyp3a4-victim@1.0.0-draft` | **DRAFT** until a PBPK SME **and QA** sign |
| `reading_checklists/set.yaml` (17 checklists) | 0.2 | **UNVERIFIED** |
| `modeler_project/*.yaml` (7) — source selection, evidence grading, fit bounds, client reconciliation, intake rules, M15 draft, dataroom rules | 0.1–0.4 | **UNVERIFIED, and NOT LOCKED** |
| `docs/PBPK_MODELING_WORKFLOW.md` (MS-01) | **v1.4.1** | v1.0 "FINALIZED for engineering"; v1.1, v1.2, v1.3, v1.4 and v1.4.1 each **UNVERIFIED**, owner-approved, awaiting SME sign-off |

`docs/SME_SIGNOFF.md` is the register of what awaits sign-off. **`[DOC≠CODE]`** It understates the surface: it records
"525 markers in 102 files" on 2026-12-08, while re-running its own documented sweep at this commit gives **590 markers
in 132 files**; its version column is stale in at least three places (MS-01 1.3 vs 1.4.1, acceptance 2026.2-draft vs
2026.3-draft, the slot catalogue 0.2 vs 0.5); and the 17 reading checklists have **no register item at all**.

### 15.3 Acceptance criteria, verbatim

`rulesets/pbpk_acceptance_criteria.yaml`, with the sources it cites:

| Tier | Meaning | AUC / Cmax | DDI ratios | Min fraction within | \|PE\| rule (2026.3-draft) |
|---|---|---|---|---|---|
| **high** | "PBPK replaces clinical data or is the key source for labeling" | 1.25-fold | 1.25-fold | **1.0** | < 10 %, strict, AUC and Cmax, **all roles**, fraction 1.0 |
| **medium** | "PBPK supports a decision together with substantial clinical evidence" | 1.5-fold | Guest δ = 2 | 0.8 | same |
| **low** | "Exploratory or internal decisions; mechanistic understanding" | 2.0-fold | 2.0-fold | 0.8 | same |

Cited sources: EMA/CHMP/458101/2016 Appendix 2 ("the acceptance criteria … depends on the regulatory impact and needs
to be considered separately for each application"); ICH M15 Step 4 §2.2.1 and §3 (criteria pre-defined by the sponsor
in the MAP, commensurate with model risk); Li, Sun & Zhang, *Pharmaceutics* 2025;17(11):1413 for the 0.8–1.25-fold FDA
review benchmark; Guest et al., *DMD* 2011;39:170-173 for the DDI limits. The \|PE\| < 10 % rule is explicitly
**the owner's project standard, "stricter than any FDA / EMA PBPK default"**, with an IVIVC precedent cited and
marked `[VERIFY]`.

Three implementation details that matter: the rule is **strict** (9.9 % passes, 10.0 % fails); groups are formed by
`(role, analyte, group, quantity)` so "a good fasted fit cannot hide a failing fed prediction" and a good parent fit
cannot hide a failing metabolite; and **an empty group set fails** — a campaign with nothing to judge does not pass.

### 15.4 The record layer — what is genuinely built

| Control | Implementation | Verified in this inspection |
|---|---|---|
| **Two independent hash-chained audit trails** | `modeler_project/audit.py` (per-tenant `audit.jsonl`, `row_hash = sha256(prev_hash + "\|" + canonical_json(event))`, appended under a threading lock **and** `flock`, `verify()` returning the index of the first broken link) and `intake_store.py` (per-project chained logs reporting four distinct problem kinds, with torn-tail detection and repair) | yes |
| **The mirror is called before the file line exists** | `audit.py:100-102`: "Raising stops the append, so no event exists only in the file" — a Part 11 database refusal kills the append | yes |
| **Postgres Part 11 store** | `migrations/0001_core.sql:118-165` — `reject_mutation()` triggers, `REVOKE UPDATE, DELETE, TRUNCATE ON audit_events, signatures`, `FORCE ROW LEVEL SECURITY`. Mandatory in production | yes |
| **Write-once artifact versions** | `store.py` — linked into place; a rewrite raises `ImmutableVersionError` | yes |
| **Signatures bound to a record hash** | `signatures.py` (locked) — 11.50 manifestation (printed name, UTC, meaning), 11.70 binding to the record's SHA-256, meanings `Authored/Reviewed/Approved/QA Released` | yes |
| **Signature hardening after two named incidents** | the record id must be `"{project_id}/…"` **and** the bytes must be a MAP this project staged; a curator cannot approve their own MAP; `OWN_ENDPOINT` refusal | yes |
| **Reproducibility gate** | `reproducibility.py` (locked) — a manifest hashing every file and itself hashable/signable; byte-exact comparison for deterministic files and **cell-by-cell CSV comparison at 1e-6** for numeric tables; a real `rerun_all.R`; a deterministic zip | yes |
| **Export blocked unless the reproduction passed** | `package_activities.py:411-419` | yes |
| **The real-data rule (D-19)** | `data_origin.py` — a verdict on synthetic or illustrative data is "TEST ONLY" and cannot be signed outside an exploratory project | yes |
| **Engine identity on every record** | a fixture is recorded as `software-fixture:<name>`, never as PK-Sim; `QUALIFIED_ENGINE_ID == "ospsuite-12.4.4"` is pinned to the golden catalogue | yes |
| **Validation pack (GAMP 5)** | `report/validation_pack.py` — URS → FS → test → evidence, from the requirements file, the `req` trace matrix, JUnit (OQ) and signed IQ/PQ records. **A missing record renders as `missing`, never as a pass.** `PQ-01` fails unless the engine was PK-Sim | yes |
| **The report refuses unsourced numbers** | `report/mar.py` — every figure in prose must be a `{{value:…}}` / `{{table:…}}` / `{{figure:…}}` token resolved from an evidence set; `render_markdown(strict=True)` **refuses to render** otherwise | yes |

### 15.5 Three governance gaps a reviewer must know

**(a) A disclosed deviation from 21 CFR 11.200 that the signature record cannot reflect** (reverted on the server; the mechanism remains — see the dated note below).
`compliance/signatures.py:3-6` (a **locked** file) states: *"11.200: both identification components (password and
second factor) are re-verified at every signing."* The committed Keycloak realm implements exactly that — verified in
this inspection, the `modeler loa2 signing` flow has `conditional-level-of-authentication`, `auth-password-form` and
`auth-otp-form` all REQUIRED. **But** `deploy/keycloak/README.md:14-18` discloses: *"TEMPORARY on adt-server (the
owner, 2026-11-27): the code is asked of `modeler-admin` only … everyone else re-enters the password alone"*,
implemented by `deploy/server/keycloak.sh cmd_authenticator` (`:306-354`), which moves the code step into a
role-conditioned sub-flow **and clears everyone else's pending authenticator enrolment**. The signing flow still
returns `acr=loa2`, and `sign_after_step_up` trusts that `acr` and stamps `auth_method="oidc:loa2"`.

*Consequence:* while that deviation is active on a server, a non-admin signature is **single-factor but recorded as
two-factor**, and nothing in the code, the signature record or the health output marks it. It is disclosed in two
documents, reversible with one command (`keycloak.sh authenticator on`), and is **not** carried as an item in
`docs/SME_SIGNOFF.md`. *This document cannot verify the live state of any server from the repository* — what is
verifiable here is the mechanism, the disclosure and the gap in the record.

> **Added 2026-12-17, after the server was checked read-only. This is not a check made from the repository.**
> The `adt-server` deployment was queried on 2026-12-16 (read-only, every query under
> `default_transaction_read_only`): the `modeler loa2 signing` flow requires the code of **everyone** — `auth-otp-form`
> is REQUIRED and the admin-only sub-flow is DISABLED — so **the live exposure is closed**, and **T103** is raised
> because three documents, `deploy/keycloak/README.md` among them, still describe it as admin-only.
>
> **No mis-recorded signature exists either.** All 12 Part 11 signatures in `modeler.signatures` are
> `auth_method="oidc:loa2"`, dated 2026-12-04 → 2026-12-10, by one signer who holds **no** `modeler-admin` role; that
> signer's TOTP credential was created **in the same minute as the first signature**. Under the deviation a non-admin
> is never prompted for a code and their pending enrolment is *cleared*, so a non-admin enrolling at the instant of
> first signing is only possible if the code was already required of non-admins by then — i.e. the window
> (from 2026-11-27) closed **before the first signature existed**. A non-admin who could sign but has not
> (`potus`: 0 OTP credentials, 0 pending enrolments, 0 signatures) is consistent with the same reading.
>
> What therefore remains of this finding is **one durable defect, not a Critical exposure**: `sign_after_step_up`
> infers two factors from **`acr` alone**, so the same mis-recording would recur silently the next time anyone runs
> `keycloak.sh authenticator off`. The fix is to stamp from what was actually asserted — the OIDC `amr` claim
> distinguishes `["pwd","otp"]` from `["pwd"]`, where `acr` carries only a level. That touches a locked file and needs
> the owner's approval. A second gap found in the same check compounds it: **Keycloak admin event storage is off**
> (`admin_event_entity` holds 0 rows), so a change to the authentication flow that governs signing leaves **no record
> at all** — which is why the revert time above had to be inferred from credential timestamps rather than read.
>
> §27's register is unchanged by this: the open questions there do not depend on it.

**(b) GAMP 5 traceability is half-complete.** `docs/validation/requirements.yaml` (a locked URS) claims "Version 2
covers every id the tests trace", and the continuation package says "every traced id covered with no gap". The URS
holds 44 ids; the tests declare **74** distinct `@pytest.mark.req` ids, so **30 traced ids have no requirement
entry** (including `T-30`, the end-to-end gate itself, and the whole `FS-*` and `T7x–T9x` families). The pack
crosses only URS → matrix, so the orphans are silently dropped; CI prints the gaps but never fails on them; and no
test enforces marker ↔ URS consistency. An id-format split (`T74` vs `T-74`) would also defeat an automated match.
The claim that is true is the *reverse* one: every URS requirement **is** traced.

**(c) Four of fifteen documented Part 11 controls have no implementation.**
`docs/ARCHITECTURE_PACK.md` §5.8 claims Object Lock WORM storage (§11.10(c)), permission scopes
`sign:review`/`sign:approve`/`sign:qa_release` (g), mTLS/SPIFFE workload identity (h) and a training-record gate (i).
Searching returns **zero hits** for SPIFFE, mTLS, the three scopes and any LMS or training record; Object Lock exists
only as a comment while the object store itself is "not built". Real substitutes exist for (g) — realm roles plus
`SignatureMeaning` — and for (h) — engine-id and digest enforcement — but §5.8 must not be read as a compliance
statement.

**Also worth stating plainly:** **"ALCOA+" appears nowhere in the repository.** The corpus maps controls to 21 CFR
Part 11 clause numbers, never to the ALCOA+ framing; an architect expecting that mapping will not find one.

### 15.6 Model evaluation lifecycle

```mermaid
stateDiagram-v2
  direction TB
  [*] --> Planned

  Planned: PLANNED — in the signed MAP<br/>split frozen · acceptance tier and criteria recorded VERBATIM (D-35)<br/>fit bounds and plausibility per parameter · diagnostics ruleset version pinned<br/>external values BLINDED (D-15)

  Planned --> Calibrated: S1 · S2 · S3 · SM
  Calibrated: CALIBRATED (internal studies only)<br/>per round: simulate -> NCA at the observed times -> acceptance<br/>fit judged in the round it happened (post-fit re-simulation)<br/>VPC gate at S1/S2: >= 80 % of points in the 5-95 % band<br/>fit findings: AT_BOUND · MULTIPLE_OPTIMA · HIGHLY_CORRELATED · POORLY_DETERMINED

  Calibrated --> Refined: SJ (MS-01 v1.1, UNVERIFIED)
  Refined: JOINTLY REFINED<br/>one fit over every internal study, equal study weights<br/>S1 parameters CLAMPED to their S1 95 % CI (compensation guard)<br/>kept only if every internal study passes AND GMFE does not worsen

  Calibrated --> Regression: a fit changed the CPF
  Regression: NO-REGRESSION GATE<br/>re-judge every earlier passed stage on the new values
  Regression --> Refined: remedy — one joint fit
  Regression --> Escalated: remedy failed -> "regression"
  Refined --> InternalValid

  Calibrated --> InternalValid: no CPF change
  InternalValid: S4 INTERNAL VALIDATION<br/>every trained study re-simulated ONCE from the final CPF<br/>NEVER fitted · VPC reported, not gated<br/>failure ESCALATES (a stage passed on stale values, or stages interact)

  InternalValid --> ExternalValid: passed
  ExternalValid: S5 EXTERNAL VALIDATION<br/>held-out core-class studies from the final CPF<br/>fasted and fed judged as SEPARATE groups<br/>"not achievable" with no external study — a DOCUMENTED LIMITATION

  ExternalValid --> Feedback: failed (MS-01 §6.6)
  Feedback: FEEDBACK CYCLE (v1.2, UNVERIFIED)<br/>diagnosis with S5 sensitivities<br/>SIGNED choice: limitation / learn / new evidence / stop<br/>capped at one learn cycle per study class
  Feedback --> Planned: learn / new evidence -> a derived MAP, cycle 2, 3 …
  Feedback --> Escalated: stop

  ExternalValid --> SignGate: passed
  SignGate: AWAITING SIGNATURE<br/>the S4/S5 evaluation is SIGNED before any prediction (MS-01 §4 S6, D5)
  SignGate --> Predicted: signed

  Predicted: S6 PREDICTION<br/>local sensitivity over FITTED and PREDICTED parameters<br/>200-sample uncertainty -> 5/50/95 % AUC and Cmax intervals<br/>(correlations NOT propagated)<br/>applications: only vbe-crossover runs

  Predicted --> Packaged: S7
  Packaged: S7 PACKAGE<br/>MAR (MD · DOCX · PDF/A-2b) with an evidence index<br/>M15 table · bundle manifest hashing every file<br/>FRESH-ENGINE RE-RUN compared at 1e-6<br/>.pksim5 per simulation (not yet run in a campaign)<br/>zip released ONLY if the reproduction passed

  Packaged --> [*]
  Escalated: ESCALATED<br/>resume blob written · owner chooses retry / accept_best / abort<br/>EVERY option requires a signature
  Escalated --> Calibrated: retry
  Escalated --> [*]: abort

  note right of Packaged
    NOT IMPLEMENTED: the MAR signature,
    and M15 influence/consequence capture.
    A verdict on non-real data is
    "TEST ONLY" and cannot be signed (D-19).
  end note
```

---

## 16. Multidimensional scientific project representation

> **Read this framing first.** The 46-dimension list below comes from **the specification this document answers**, not
> from the repository. Searching all of `docs/` and every tracked source file for "46 dimension", "project
> representation", "capability matrix", "reusable activities", "hypothesis-driven modelling", "parameter intelligence",
> "dynamic orchestration" and "application-aware UX" returns **zero hits**. §§16–22 are therefore a **synthesis**: the
> frame is the specification's, and every cell is filled from primary evidence — the CPF, the parameter registry, the
> slot catalogue and its split metadata, the study record, the brief, the requirement templates, the analysis
> templates and MS-01. Nothing in §§16–22 should be cited as an existing platform concept.

**Status key:** **FULL** — a first-class, typed, persisted field that downstream code reads · **PARTIAL** — represented
but incompletely, or captured and not used · **DECLARATIVE** — recorded in the brief or a decision for the record only
· **NONE** — no representation.

### 16.1 Dimensions 1–12: question, methodology, molecule

| # | Dimension | Representation | Fields / schema | Files | Supported categories | Downstream use | Missing |
|---|---|---|---|---|---|---|---|
| 1 | **Modeling application** | **FULL** | `brief.qoi.applications` (a list of APP codes); `MapApplication{template, template_version, inputs}`; `APPLICATION_SUPPORT[code] → (mode, reason)` | `brief.py:99-106`, `campaign/map.py:290-333`, `plan.py:286-318` | 19 codes, APP-01…APP-19 | the split's rule 4 (which flagged class validates which application); the S6 application step; the MAP's limitations | **2 of 19 run**; no application changes the stage plan; no new template can be added without new code |
| 2 | **Question of interest** | **FULL** (as prose) | `MapDocument.objective`; `brief.qoi.*`; the room's question card | `campaign/map.py`, `dataroom/stages.py` | free text, plus a structured `QuestionOfInterest{food_effect, measured_fed_solubility, planned_applications}` that the **split** depends on | the MAP; the split; the M15 table | the question is not decomposed into sub-questions, and nothing derives an analysis strategy from it |
| 3 | **Context of use** | **FULL** (as prose) | `MapDocument.context_of_use`; `brief.qoi.context_of_use` | same | free text | the MAP; the M15 table; the MAR | not machine-readable; **no CoU-scoped qualification** (§6.10) |
| 4 | **Scientific objectives** | **PARTIAL** | folded into `objective` + `applications` + the acceptance tier | — | — | — | no separate objective hierarchy, no success criterion per objective beyond the tier |
| 5 | **Modeling methodology** | **PARTIAL** | implicit: whole-body PBPK on PK-Sim's template. Method *choices* are the two `dist.*` branches | `campaign/map.py:54`; `catalog.json` calculation methods | partition-coefficient and permeability calculation methods, from the harvested catalogue | S1 branch comparison | the methodology is fixed; nothing represents an alternative modelling approach (compartmental, popPK, QSP) |
| 6 | **Molecular modality** | **DECLARATIVE** | `brief.scope.modality`; a D-28 scope gate | `feasibility.py` scope gates | small molecule supported; anything else **`NOT_SUPPORTED` at the gate** | feasibility; the MAP's limitations | no modality-specific model structure; biologics refused ("the builder makes small-molecule models only") |
| 7 | **Molecular classification** | **PARTIAL** | drug identity: PubChem CID, SMILES, RDKit-derived structure values | `identity.py` (213 l) | — | the brief; MW/logP cross-checks | no chemical-class taxonomy, no structural alerts |
| 8 | **Physicochemical properties** | **FULL** | `phys.mw`, `phys.logp`, `phys.pka.{acid/base}.{i}`, `phys.pka.neutral`, `phys.solubility.ref`, `.ref_ph`, `.table`, `phys.halogens.{F,Cl,Br,I}`, `bind.fu`, `bind.partner`, `perm.cellular`, `perm.intestinal`, plus any `cmpd.<harvested name>` | `parameters/registry.yaml`, `cpf/build.py:507-590` | with units, storage units, physical bounds and a ValueOrigin method each | the compound building block; S1/S2 fit candidates; the slot review | — |
| 9 | **Biopharmaceutical classification** | **DECLARATIVE** | the BCS class is a brief field and a room question; the **dose number** is computed from the reference solubility and dose | the brief; the room's solubility decision | BCS class as stated | reported; informs the solubility decision | the BCS class **drives nothing** in the model or the plan |
| 10 | **Pharmacokinetic characteristics** | **FULL** | observed: `NcaResult{c_max, t_max, t_last, c_last, auc_last, lambda_z, t_half, auc_inf, n_terminal_points}`; predicted: the same, from the engine's own profiles; plus the engine's 31 harvested PK parameter names | `nca.py`, `campaign/evaluate.py`, `catalog.json` | — | the acceptance gate; diagnostics; the MAR | no clearance/volume *concepts* as first-class objects — they exist only as CPF parameters and NCA outputs |
| 11 | **Pharmacodynamic mechanisms** | **NONE** | — | — | — | — | **Refused at the feasibility gate**: "MS-01 §6.9: a MoBi PD module, out of v1.0". `pd.*` is reserved in MS-01 and absent from code |
| 12 | **Drug product category** | **PARTIAL** | `brief.products[]` with `PRODUCT_ROLES = (TEST, RLD, REFERENCE, SOLUTION, OTHER)`; the room's product facts (strength, batch, role) | `brief.py:107`, `dataroom/`, `delivery_map.py` | 5 roles | the VBE template's TEST/RLD inputs; the delivery map | no product *category* taxonomy beyond the role |

### 16.2 Dimensions 13–22: product, formulation, biology

| # | Dimension | Representation | Fields / schema | Files | Supported categories | Downstream use | Missing |
|---|---|---|---|---|---|---|---|
| 13 | **Dosage form** | **FULL** | `StudyRecord.formulation` | `campaign/split.py:66-72` | `solution`, `suspension`, `ir_tablet`, `ir_capsule`, `mr`, `other` | classification → stage assignment; the formulation building block | `mr` classifies but has no release model of its own beyond a Weibull |
| 14 | **Route of administration** | **FULL** for three, **DECLARATIVE** for five | `StudyRecord.route`; `brief.ROUTES`; `BUILDER_ROUTES` | `split.py:54-59`, `feasibility.py:180-187` | **buildable:** `iv_bolus`, `iv_infusion`, `oral`. **declarable only:** `subcutaneous`, `intramuscular`, `dermal`, `inhalation`, `other` | the protocol; stage assignment (IV→S1, oral→S2/S3) | a non-buildable route is `NOT_SUPPORTED` with the route "needs a harvested PK-Sim protocol of that application type, or a MoBi extension" |
| 15 | **Drug-release mechanism** | **FULL** for Weibull and particles | `form.{name}.type`, `.weibull.{t50,shape,lag,suspension}`, `.particles.{radius,thickness,distribution}`, `.bins` | `cpf/formulations.py`, `dissolution.py` | Dissolved, Weibull, particle dissolution, particle bins | the formulation building block; S3 fit candidates; the in-vitro Weibull fit | **Lint80 and table release are not placed**; the fed-solubility factor has **no engine binding** |
| 16 | **Formulation technology** | **PARTIAL** | composition (Q1/Q2) is read from a client document as facts; it reaches no model parameter | `dataroom/` | — | reported, reconciled | no excipient or process representation |
| 17 | **Formulation complexity** | **NONE** | — | — | — | — | nothing grades complexity |
| 18 | **Multiple active ingredients** | **PARTIAL** | a **model system** can carry several compounds, and `products` records the dose fraction each dosed compound receives — "it carries the salt correction and the enantiomer ratio … required input, never a default" | `system.py` | parent / metabolite roles; co-parents; racemic sums | multi-compound simulation; per-analyte gating | a fixed-dose combination is not a modelled concept (APP-?: no code); only phase-2 multi-compound exists |
| 19 | **Metabolites** | **FULL** (UNVERIFIED) | `ModelSystem.roles`, `.formation{Formation}`, `.analytes{Analyte}`, `.observers`; `METABOLITE_STAGE = "SM"`; fit ids `<compound>::<id>` and `::formation` | `system.py`, `campaign/map.py:70-76` | parent · metabolite · both (dosed and formed) | stage SM; per-analyte acceptance groups; per-analyte diagnosis | observers are **copied verbatim from a published snapshot, never composed**; phase 1 fits only the parent's plasma |
| 20 | **Biological targets** | **PARTIAL** | `bind.specific.{partner}.{koff,kd}`; `bind.partner` | the registry | specific binding partners | the compound building block | no target-engagement or occupancy concept (that is PD) |
| 21 | **Enzymes and transporters** | **FULL** | `elim.hepatic.{enzyme}.*`, `transp.{name}.*`, `ddi.perp.{molecule}.*`; expression profiles per molecule; 18 harvested process types | `reference/osp_import.PROCESS_PARAMETERS`, `expression.py`, `data/expression_library.json` | first-order CLspec, Michaelis-Menten Km/Vmax, kcat, intrinsic clearance, GFR, tubular secretion, active transport, inhibition, induction | processes on the compound; S1/S2/SM fit candidates; the S0 expression check | **a molecule absent from the harvested expression library cannot be placed, and S0 says so** |
| 22 | **Genotypes and phenotypes** | **PARTIAL** | `StudyRecord.genotype` → class `PGX`; `inactive_processes` lets a study's simulation switch a pathway off (the recorded example is CYP2C19 poor metabolisers) | `split.py`, `round_build.py` | a genotype label; per-study process deselection | a PGX study is flagged and **never fitted in S1–S3**; it validates an APP-05 application at S6 | **APP-05 is `not_supported`: "S6 simulates no genotype other than the studies' own"**. A validation finding records that there is no genotype *dimension* — an arm pools EM/IM/PM |

### 16.3 Dimensions 23–34: physiology, population, study design

| # | Dimension | Representation | Fields / schema | Files | Supported categories | Downstream use | Missing |
|---|---|---|---|---|---|---|---|
| 23 | **Organ and tissue physiology** | **PARTIAL** | PK-Sim's own population physiology, scaled to the study's weight and height; overridable per parameter via `indiv.*` at harvested `Organism\|…` paths; the kidney read back from the engine (`Organism\|Kidney\|GFR`, `\|Blood flow rate`, `Organism\|Hematocrit`) | `cpf/build.py:279-295`, `kidney.py` | whatever the engine exposes | the individual building block; the GFR-fraction ceiling `1/(FF × fu)` | the product does not *model* physiology — it parameterises PK-Sim's. The B:P form of the ceiling is "an open SME question and is not built" |
| 24 | **Disease characteristics** | **DECLARATIVE** | `StudyRecord.population_type` (`healthy`\|`patient`) and `special_population` | `split.py:76-82` | `pediatric`, `hepatic_impairment`, `renal_impairment`, `pregnancy`, `elderly` | such a study is classed `SPECIAL` and **never fitted in S1–S3** | no disease physiology model; APP-06…APP-10 are all `not_supported` |
| 25 | **Population characteristics** | **FULL** for a simulated population | `Demographics{population, sex, age_years, age_min, age_max, weight_kg, height_cm, proportion_of_females, sex_reason}`; the engine's harvested species and human populations | `split.py:88-120`, `catalog.json` | 8 species, the engine's human populations (default `European_ICRP_2002`) | the individual; the VPC population; virtual BE | — |
| 26 | **Individual characteristics** | **FULL** | the same `Demographics`, plus `published_individual` carrying a reference model's own physiology, expression **and seed** | `split.py:154-182` | — | the individual building block; the reference round trip | — |
| 27 | **Physiological variability** | **PARTIAL** | between-subject: a PK-Sim population over the study's age range (100 individuals for the VPC). Intra-subject: the VBE template's `variability` input on a named PK-Sim path, **never defaulted** (D-26) | `campaign/vpc.py`, `vbe.py`, `analysis_templates/vbe-crossover.yaml` | population ranges; per-path CV % for an occasion | the VPC gate; virtual BE occasions | no covariate model, no inter-occasion variability beyond the VBE occasion, no correlation structure |
| 28 | **Dose and dosing regimen** | **FULL** | `dose_mg`, `dose_per_kg`, `infusion_time_min`, `dosing_interval_h`, `n_doses`, `dose_phases[{dose_mg, n_doses, interval_h, start_h}]`, `water_ml_per_kg` | `split.py:133-153,183-240` | single · fixed-interval multiple · phased (loading then maintenance) · per-kg | the protocol; the dose-dependence diagnosis | a validation finding records that **a multiple-dose study is not sent from the room today, by design** |
| 29 | **Clinical events and administration conditions** | **FULL** | `food_state`, `meal_type`, `meals[{time_h, template, name, parameters}]`, `inactive_processes`, `default_simulation_values`, `solver`, `water_ml_per_kg` | `split.py:183-240`, `round_build.py` | fasted/fed; **harvested PK-Sim meal templates only**; per-study process deselection and solver settings | events on the simulation; the S3 fed stage | an arbitrary clinical event (vomiting, rescue medication) is a *data exclusion*, not a modelled event |
| 30 | **Clinical study design** | **FULL** | `design` (SD/MD), `crossover`, `n`, `n_timepoints`, `statistic`, `lloq`, `matrices`, `multiple_dose_levels`, `co_medication`; and the derived `StudyClass` | `split.py` | 11 study classes | classification · information score · split · stage assignment | parallel and replicate BE designs are not modelled as such |
| 31 | **Clinical observation types** | **PARTIAL** | `matrices` (default plasma; urine/faeces recognised and **scored** but **not simulated** — "excreta need task T-11"); observed profiles with spread and LLOQ; `Statistic` ∈ individual/mean_sd/mean; the 34 observed split dimensions in `slots/metadata.yaml` | `split.py`, `slots/metadata.yaml`, `reference/osp_import` | plasma concentration · PK tables · dissolution | the fit's datasets; the acceptance gate | **only plasma is simulated and judged**; APP-15 tissue exposure is `not_supported` — "S6 reports plasma AUC and Cmax only" |
| 32 | **Experimental data types** | **FULL** | `DATA_CATEGORIES` (15): physchem, binding, in_vitro_adme, clinical_pk_iv, clinical_pk_oral, clinical_pk_fed, clinical_pk_md, clinical_pk_special, clinical_ddi, dissolution, rld_data, bioanalytical, urine_feces, formulation, other | `brief.py:110-114` | 15 | the data plan; the requirement matrix; provider assignment | — |
| 33 | **Test and reference products** | **FULL** | `PRODUCT_ROLES`; per-product dissolution profiles; the VBE template's `test_formulation` / `reference_formulation` as **CPF formulation names** | `brief.py:107`, `dissolution.py`, `vbe-crossover.yaml` | TEST, RLD, REFERENCE, SOLUTION, OTHER | virtual BE; f2; the delivery map | — |
| 34 | **Geographical and ethnic population differences** | **PARTIAL** | `Demographics.population` (the engine's own population identifiers, e.g. `European_ICRP_2002`); `brief.proj.agencies` for the regulatory geography | `split.py:88`, `catalog.json` | whatever PK-Sim exposes | the individual; the population | **APP-10 (geriatrics, obesity, ethnicity) is `not_supported`: "S6 simulates no population other than the studies' own"** |

### 16.4 Dimensions 35–46: evidence, model, regulatory, deliverables

| # | Dimension | Representation | Fields / schema | Files | Supported categories | Downstream use | Missing |
|---|---|---|---|---|---|---|---|
| 35 | **Available scientific evidence** | **FULL** | EVIDENCE artifacts (one per item, a new version per decision) with target CPF id, value, unit, quote, page, conditions, source type; DOCUMENT artifacts with quotable pages; DATASET artifacts with an origin | `evidence_register.py`, `documents.py`, `dataset_register.py` | client · literature · figure-digitised · OSP library · synthetic · illustrative | the CPF assembly; the MAP's parameter table; the MAR's evidence index | — |
| 36 | **Evidence quality and uncertainty** | **FULL** | the A–D grade (`evidence_grading.yaml` v0.1); `Uncertainty{sd, cv_percent, ci95_lower, ci95_upper, method}` per fitted parameter; `Plausibility{lower, upper, source}`; the digitisation resolution | `evidence.py`, `cpf/models.py`, `digitize.py` | A/B/C/D; a Hessian CI | the source-selection rule D-32; `fix_and_refit`'s choice of which member to fix; the MAP's `grade` column; S6 uncertainty propagation | the grading ruleset is UNVERIFIED **and unlocked**; correlations are not propagated into prediction intervals |
| 37 | **Missing and contradictory data** | **FULL** | `ParameterStatus.MISSING`; computed conflicts; `access_request` artifacts for paywalled papers; data requests A–D; readings that disagree; `unreadable` facts; the completeness report | `evidence_register.py`, `cpf/completeness.py`, `checklist_reader.py` | — | the S0 gate; the data plan; the room's "Needs you" | — |
| 38 | **Model structure and resolution** | **PARTIAL** | the structure is PK-Sim's whole-body template, not a choice. Structural *variants* are the two `dist.*` branches and process-type alternatives (`<id>@<alternative>`, `alt.select`) | `cpf/build.py:86-102`, `campaign/map.py:54` | calculation-method alternatives | the S1 branch comparison | **no representation of a model structure as an object**; the fitting-strategist plan names structure variants as unbuilt work (FS-14) |
| 39 | **Engine capabilities** | **FULL** | the harvested catalogue: 95 dimensions with units and base units, 31 PK parameter names, 8 species, the engine's human populations, 9 process types, 2 formulation types, calculation methods, expression types, event templates and 18 process-selection naming observations — plus the engine identity, image digest and `sessionInfo()` on every manifest | `catalog.json`, `catalog.py`, `runtime.py` | — | every binding decision; `NoEngineBindingError`; the MAP's `engine_image_digest` and `software_versions` | **`cpf/binding.py` — the module that checks a CPF's bindings against the catalogue — has no production caller** (§25.2) |
| 40 | **Regulatory jurisdiction** | **DECLARATIVE** | `brief.proj.agencies` (the room's question card reads e.g. "FDA" from the files) | the brief, the room | agency names as text | recorded in the MAP and the MAR | **nothing is jurisdiction-specific**: one acceptance ruleset, one report template set. `ARCHITECTURE_PACK.md` A1 anticipates "a region-specific report template set" if that assumption fails |
| 41 | **Regulatory context and model risk** | **FULL** | `Rating ∈ {low, medium, high}`; `allowed_model_risk(influence, consequence)` implementing ICH M15 §2.1.5; `MapRiskAssessment{influence, influence_why, consequence, consequence_why, tier_justification, kept_against_suggestion}`; `AssessmentTable` with `validate_table` | `m15.py`, `campaign/map.py:330-347` | 3 ratings; planning and submission stages | **the acceptance tier**; the MAP; the M15 table | the platform "checks completeness and consistency; **people assign every rating**". M15 influence/consequence capture into the final table is listed as an open S7 item |
| 42 | **Scientific and project constraints** | **FULL** | the campaign time budget and its per-stage split; `max_rounds_per_stage`; `ESCALATION_TRIGGERS`; `split_limitations`; the MAP's acknowledged application limitations; the feasibility register | `campaign/map.py`, `feasibility.py` | — | `_limits`; the stage loop; the MAR's limitations section | the one-hour goal is a *target*, not an enforced constraint; the planner's `seconds_per_simulation` is a literal (§6.8) |
| 43 | **Calibration criteria** | **FULL** | per-stage fit candidates, branches, round caps and budgets; per-parameter bounds, scale and plausibility; fit groups; the acceptance tier plus a stricter internal \|PE\| target; the diagnostics ruleset version | `campaign/map.py`, `fit_spec.py`, `diag_rules.yaml` | — | every round | the criteria are MS-01's, identical for every project (§11.4) |
| 44 | **Validation criteria** | **FULL** | the INTERNAL/EXTERNAL/SUPPORTIVE split with its rationale and limitations; S4 (every trained study re-simulated, never fitted) and S5 (held-out studies, fasted and fed as separate groups); the VPC gate; D-15 blinding; the real-data rule | `campaign/split.py`, `local_runner._run_validation`, `data_origin.py` | — | S4, S5, the signature gate | "not achievable" where there is no external study — a documented limitation, not a pass |
| 45 | **Prediction and extrapolation scope** | **PARTIAL** | S6 runs local sensitivity and 200-sample uncertainty over the **internal** studies' simulations, plus any pinned analysis template | `campaign/prediction.py`, `package_activities.py`, `vbe_activities.py` | one template: `vbe-crossover` | S6 | **this is the product's biggest scope gap**: S6 "simulates no population, genotype or regimen other than the studies' own", so extrapolation — the purpose of most PBPK applications — is not implemented |
| 46 | **Expected scientific deliverables** | **FULL** | the MAR (Markdown, DOCX, PDF/A-2b) with an evidence index; the ICH M15 table; the bundle manifest; `rerun_all.R`; `.pksim5` projects; the GAMP 5 validation pack (URS/FS/RTM/IQ/OQ/PQ) | `report/*`, `reproducibility.py`, `package_activities.py` | — | S7; the download API | **the MAR is not signed**; PDF/A-2b conformance on the server is UNKNOWN from the repository |

### 16.5 Dimensions the product represents that the list omits

Six first-class dimensions in this platform have no entry in the 46:

| Extra dimension | Where | Why it matters to a next-generation layer |
|---|---|---|
| **Data origin (real vs synthetic vs illustrative)** | `data_origin.py` — `REAL_ORIGINS`, and an *unrecorded* origin is not real | It gates signing. A whole class of runs produces "TEST ONLY" verdicts that cannot be signed. Any new layer must carry it |
| **Engine identity and image digest, per record** | `runtime.py`, every `EngineManifest`, every MAP | A fixture run can never be mistaken for PK-Sim in a record; PQ-01 depends on it |
| **Artifact staleness and lineage** | `workspace.stale_reasons`, `derived_from` | Computed, never stored, and recursive. It is how the product knows a signed MAP no longer matches its inputs |
| **Who said it, and whether a person confirmed it** | `FieldStatus` on every brief field; room authorship; the slot states `matched`/`assumed`/`empty`/`to_be_fitted`/`default` | The agent-vs-person boundary is a *data* property, not just a process rule |
| **Blinding state (D-15)** | `blinding.py`, `blinded_sources.py`, `audit_masks.py` | External values are hidden until the MAP is signed, and the reveal is audited. Masking applies to the *view*, never to the hashed bytes |
| **Analyte gating** | `MapScenario.gated`, `system.gated` | Whether a measurement is *judged* or merely *reported beside* the gate at a given stage — the mechanism that lets a metabolite be shown without contaminating the parent's verdict |

### 16.6 Summary by status

| Status | Count | Dimensions |
|---|---|---|
| **FULL** | 26 | 1, 2, 3, 8, 10, 13, 14*, 15*, 19, 21, 25, 26, 28, 29, 30, 32, 33, 35, 36, 37, 39, 41, 42, 43, 44, 46 |
| **PARTIAL** | 14 | 4, 5, 7, 12, 16, 18, 20, 22, 23, 27, 31, 34, 38, 45 |
| **DECLARATIVE** | 5 | 6, 9, 24, 40, and 14* again |
| **NONE** | 2 | 11 (pharmacodynamics), 17 (formulation complexity) |

\* Dimension **14 (route of administration)** is counted in two rows deliberately: `iv_bolus`, `iv_infusion` and
`oral` are FULL, while `subcutaneous`, `intramuscular`, `dermal`, `inhalation` and `other` are declarable in the
brief and **not buildable**. Dimension **15 (drug-release mechanism)** is FULL for Weibull and particle dissolution
only; Lint80 and table release are not placed. The rows therefore total 47 entries over 46 distinct dimensions.

---

## 17. Application-specific capability matrix

Each row is assessed from code, not from the feature catalogue. **Engine limitation** distinguishes what PK-Sim
cannot do from what the *product* has not built. Where the product's own `APPLICATION_SUPPORT` entry exists, its
verbatim reason is quoted.

| Application | Scientific support | Inputs available | Computational support | Agent support | Evaluation support | Missing | Engine limitation |
|---|---|---|---|---|---|---|---|
| **PBPK model development** (APP-01) | **IMPLEMENTED** — "S0–S5 build, fit and validate the model; S7 reports it" | CPF, studies, split, MAP | the whole S0–S7 loop on real PK-Sim | the intake, room and slot agents feed the CPF; the strategist chooses actions | S4 internal, S5 external, VPC, acceptance tiers, MAR | clinical-data proof: §4.1 lists "clinical-data proof" as missing for S1, S2 and S5 | none |
| **PBBM** (APP-11 absorption and formulation) | **IMPLEMENTED** — "S2 and S3 fit absorption and the formulations" | dissolution profiles, f2, Weibull fits, particle inputs | S2 and S3 fit loops; the in-vitro Weibull fit is engine-confirmed | the room reads dissolution reports and proposes release fits | S3 is "**Partial — PK-Sim**"; the fed sub-loop is missing | `food.fed_solubility_factor` **has no engine binding**; Lint80 and table release are not placed | none for Weibull/particles |
| **PK/PD** (APP-17) | **NOT SUPPORTED** — "the campaign has no PD model" | — | — | — | — | everything | PK-Sim alone cannot; the documented route is **MoBi (F-306) or rxode2**, both P2, neither built (§6.6) |
| **Population PK** | **NOT FOUND** | — | population *simulation* only | — | VPC | all estimation | out of scope for PK-Sim; no NLME tool is integrated |
| **Virtual bioequivalence** (APP-14) | **IMPLEMENTED (illustrative)** — "S6 runs the `vbe-crossover` template once its inputs are given" | TEST/RLD CPF formulations, intra-subject CV on a named PK-Sim path, subjects, trials, seed, PoS threshold, the observed BE study — **every one `never_default`** (D-26) | both arms on the same individuals on separately seeded occasions; K trials × n; GMR CIs; PoS per metric and jointly | — | the F-304 gate against an observed BE study; **no observed study → `NOT_VALIDATED`**; a MAR section, an M15 table row and a monitor card | **a real VBE with an observed BE study**; correlated sampling; Temporal wiring. The only recorded proof is "**illustrative** on PK-Sim (Dapagliflozin, invented TEST tablet: AUC GMR 0.979, Cmax 0.880)" | engine occasion support is qualified on PK-Sim |
| **Drug–drug interactions** (APP-03/04/13) | **NOT SUPPORTED** — "S6 runs no DDI template yet (`ddi-cyp3a4-victim` is a draft no stage runs)" | perpetrator parameters (`ddi.perp.*`) are in the registry; a DDI study is classified, split as EXTERNAL and **never fitted**; static screening exists | static ICH M12 models R1/R1,gut/R2/R3 — **gated off because the ruleset is UNVERIFIED**; Guest limits are implemented in `acceptance` | the room reads a perpetrator document and flags DDI arms | a DDI study validates its S6 application; acceptance has `AUCR`/`CmaxR` quantities | the template itself; dynamic DDI snapshots | none — PK-Sim does DDI; this is a **product** gap |
| **Food-effect prediction** (APP-12) | **PARTIAL** — "fed studies are judged at S5 as their own group; the S3 fed fit has no engine path yet" | `food_state`, meals with harvested PK-Sim templates, `PO_FED` classification, fed/fasted acceptance groups | S3 exists as a stage; fed studies are judged separately at S5 | the room reads meal records | fasted and fed as separate acceptance groups | the **fed sub-loop**: `food.fed_solubility_factor` has no engine binding, and the `fed_solubility` diagnostic rule **can never fire** (§25.2) | none |
| **Dose and regimen optimisation** (APP-18) | **NOT SUPPORTED** — "S6 does not simulate the brief's prediction regimens yet" | `dose_phases`, intervals and per-kg doses are all representable | the engine's `batch` task could do it | — | — | S6 regimen simulation | none |
| **Fixed-dose combinations** | **NOT FOUND** | a model system can hold several compounds; `products` carries dose fractions | multi-compound simulation exists | — | per-analyte acceptance groups | an FDC is not a modelled concept | none |
| **Biowaiver assessment** | **PARTIAL (via APP-14)** | BCS class is declarative; dose number is computed; f2 is implemented | virtual BE | — | the F-304 gate | a biowaiver decision framework | none |
| **Additional-strength extrapolation** | **NOT FOUND** | strengths are read per product | — | — | — | all of it | none |
| **Dissolution safe space** | **NOT FOUND** | dissolution profiles, Weibull fits, particle inputs | the `batch` task could explore release space | — | — | the whole analysis | none |
| **Clinically relevant dissolution specifications** | **NOT FOUND** | as above | — | — | — | the whole analysis | none |
| **Formulation optimisation** | **NOT FOUND** | CPF formulations are first-class | — | — | — | the whole analysis | none |
| **IVIVC** | **PARTIAL (components only)** | in-vitro dissolution + in-vivo profiles are both present and linked by product/batch | the Weibull fit converts in-vitro release into a model input; NCA on both sides | the room pairs dissolution with its product | — | a correlation/deconvolution step and its predictability checks (the \|PE\| ≤ 10 % rule's cited precedent is **the FDA IVIVC guidance**) | none |
| **Pediatric extrapolation** (APP-06) | **NOT SUPPORTED** — "S6 simulates no population other than the studies' own" | `special_population: pediatric`; age ranges | PK-Sim has paediatric populations and the catalogue harvests them | — | a paediatric study is `SPECIAL`, never fitted; it validates its S6 application | S6 population simulation | none — PK-Sim does this; a **product** gap |
| **Geriatric populations** (within APP-10) | **NOT SUPPORTED** | `special_population: elderly` | as above | — | as above | as above | none |
| **Renal impairment** (APP-08) | **NOT SUPPORTED** | `special_population: renal_impairment`; the kidney read-back and the GFR-fraction ceiling are implemented | PK-Sim has impairment populations | — | as above | as above | none |
| **Hepatic impairment** (APP-07) | **NOT SUPPORTED** | `special_population: hepatic_impairment` | as above | — | as above | as above | none |
| **Ethnic sensitivity** (within APP-10) | **NOT SUPPORTED** | `Demographics.population` carries the engine's population identifier | as above | — | as above | as above | none |
| **Long-acting injectables** | **NOT FOUND** | — | — | — | — | subcutaneous/intramuscular routes are declarable but **not buildable**; depot release has no representation | needs a harvested PK-Sim protocol of that application type |
| **Transdermal products** | **NOT FOUND** | — | — | — | — | the `dermal` route is declarable only; `requirement_drafts/dermal.yaml` is **DRAFT and inert**, every PK-Sim location `TO_HARVEST`, and it leaves "which engine or MoBi model holds them" as the engine decision | undecided |
| **Inhaled products** | **NOT FOUND** | — | — | — | — | the `inhalation` route is declarable only | undecided |
| **Biologics / complex modalities** (APP-16) | **NOT SUPPORTED** — "the builder makes small-molecule models only" | — | — | — | — | everything | PK-Sim has a large-molecule model (two-pore, FcRn) that the product does not use; TMDD is documented as needing **MoBi** (F-308, P2). `requirement_drafts/biologics.yaml` is DRAFT and inert |

### 17.1 What the pattern says

Two applications run; four more are partially there; **seventeen are declarable and refused**. The refusals cluster
into exactly three causes, and only one of them is about the engine:

1. **S6 does not simulate anything other than the studies' own scenarios** — this single gap accounts for APP-05
   through APP-10, APP-15 and APP-18 (eight applications). PK-Sim can do all of them. What is missing is a product
   step that builds a *new* individual, population, genotype or regimen from the question and simulates it.
2. **No analysis template runs except `vbe-crossover`** — this accounts for APP-03, APP-04 and APP-13. The template
   *schema*, loader, `never_default` discipline and an S6 template step all exist; `ddi-cyp3a4-victim` is written and
   DRAFT. What is missing is the steps that template's `steps:` list names.
3. **The builder is small-molecule-only, and there is no PD** — APP-16, APP-17 and, by extension, long-acting
   injectables, transdermals and inhaled products. **This is the only cluster where the engine boundary is real**, and
   it is where MoBi is the documented route.

A next-generation layer that closed cause 1 alone — a parameterised "simulate a scenario the studies did not observe"
activity — would move eight of the nineteen applications from `not_supported` to at least partially supported without
touching the engine integration.

---

## 18. Reusable scientific activity inventory

The repository has **no activity registry, no activity abstraction and no composition mechanism** (verified: zero hits
for "reusable activities" or "activity registry"; "activities" in code means Temporal activity functions). What
follows is an extraction of the *de facto* activities — units of scientific work that already exist as separable code
with their own inputs, outputs, criteria and tests. The "Composable today?" column is the honest answer for each.

| Activity | Purpose | Implementation | Prerequisites | Inputs | Outputs | Allowed parameter changes | Engine | Success criterion | Failure modes | Tests | Composable today? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Systemic disposition characterisation** | identify clearance and distribution from IV data | stage S1 — `_run_stage` + `STAGE_PLAN["S1"]` | an IV-SD internal study; a placeable elimination pathway | CPF, MAP scenarios, observed IV profiles | a fitted CPF, round records, VPC coverage | the 9 S1 candidates + 2 branches | **yes** | the acceptance gate + the VPC gate | no IV study → SKIPPED with a documented limitation; a parameter at its bound → escalate | `test_cpf.py`, `test_round_build.py`, orchestrator round tests | **No** — it is a stage in a fixed sequence, not a callable unit. The *pieces* (build → simulate → NCA → acceptance → diagnose → fit) are each callable |
| **Oral absorption characterisation** | identify permeability and solubility from oral data | stage S2 | a fasted oral internal study (solution, or the §6.3 tablet reference) | as above, oral | as above | the 6 S2 candidates (+ the S1 elimination set where the plan allows) | **yes** | as above | no oral study → SKIPPED; the recorded failure mode is a permeability fit compensating for wrong elimination (§24) | as above | **No**, same reason |
| **Formulation release modelling** | fit a tablet's in-vivo release against its in-vitro Weibull | stage S3 + `dissolution.fit_weibull` | a fed or formulation study; a CPF Weibull formulation | dissolution profiles, oral profiles | t50 and shape per formulation | `form.{name}.weibull.t50`, `.shape` | **yes** | acceptance | the fed sub-loop is missing; `food.fed_solubility_factor` has no engine binding | `test_dissolution.py`, the Weibull engine check | **Partly** — `fit_weibull` and `f2` are pure functions, callable today |
| **Metabolic clearance characterisation** | fit a metabolite's own clearance and formation | stage SM (MS-01 v1.3, UNVERIFIED) | a model system with internal metabolite data | system CPFs, per-analyte scenarios | fitted metabolite CPFs | `{metabolite}::*` candidates incl. `::formation` | **yes** | per-analyte acceptance groups | **"Partial (software)"** — no PK-Sim proof; the recorded blocker is that co-parent parameters are not S1 candidates for a racemic sum | `test_fit_spec_system.py`, system tests | **No** |
| **Transporter characterisation** | fit transporter kinetics | the `transp.{name}.kcat` candidates in S1/S2/SM | a bound transport process with an expression profile | CPF | fitted values | `transp.*` | **yes** | acceptance | **Hill kinetics are not fittable** — named as unbuilt work (FS-15) | `test_pksim_paths.py` | **No** |
| **Depot release** | — | — | — | — | — | — | — | — | — | — | **NOT FOUND** |
| **Skin absorption** | — | `requirement_drafts/dermal.yaml`, DRAFT and inert | — | — | — | — | — | — | — | — | **NOT FOUND** |
| **Disease physiology** | — | `special_population` labels only | — | — | — | — | — | — | — | — | **NOT FOUND** |
| **Population variability** | build and simulate a virtual population | the engine's `population` task + `campaign/vpc.py` | a passing PK gate at S1/S2/S4; study demographics | demographics or a population CSV, seed | per-individual outputs, a 5/50/95 % band, coverage | none | **yes** | ≥ 80 % of observed points inside the band | a VPC failure escalates — "no fit action addresses variability" | `golden_tasks.R`; `services/orchestrator/tests/test_local_runner.py` and `test_vbe_s6.py` exercise the VPC path (**there is no `test_vpc.py`**) | **Yes, nearly** — a self-contained engine task with a pure coverage function |
| **Parameter identification** | fit parameters to observed data | `_build_fit_request` → `build_fit_spec` → `plan_jobs` → `run_pi.R` → `assess_fit_round` | a fittable CPF parameter, an observed profile, an exported `.pkml`, enough budget | CPF, fit ids, simulations, bounds, seed | estimates with SD/CV/CI, correlations, findings | whatever the three filters allow | **yes** | `assess_fit` findings | `BudgetTooSmallError`; no fittable parameter; no observed profile; spec not buildable — each recorded as "FIT NOT RUN in round N (action): why" | `test_fit_spec.py`, `test_fitting.py`, `pi_smoke.R`, `pi_relative_group.R` | **Yes** — the most reusable unit in the system; `build_fit_spec` is pure and the engine task is self-contained |
| **Sensitivity analysis** | rank parameters by influence | the engine's `sensitivity` task + `package_activities.prepare_s6_jobs` | a signed S4/S5 evaluation | `.pkml`, parameter paths, steps, variation range | `sensitivity.csv`, a ranking | none | **yes** | — | — | `golden_tasks.R` | **Yes** |
| **Identifiability assessment** | decide what can be told apart | `campaign/identifiability.py` (before) and `identifiability.py` (after) | sensitivity rows; a correlation matrix | candidates, sensitivities, correlations | an identifiable set; which member to fix | `fix_and_refit` | no (pure) | — | a candidate with no sensitivity row is an **error**; neither member more reliable → escalate | `test_identifiability_loop.py` (9 tests) | **Yes** as functions — **but `identifiability_activities.py`, which would run it inside the loop, has no caller outside tests** |
| **Uncertainty propagation** | turn parameter uncertainty into prediction intervals | `campaign/prediction.py` + the engine's `batch` task | fitted parameters with uncertainty | CPF, 200 samples, ±10 % | 5/50/95 % AUC and Cmax intervals | none | **yes** | — | correlations not propagated | `packages/pbpk-domain/tests/test_identifiability_loop.py` is the only committed test that imports `campaign.prediction` (**there is no `test_prediction.py`**) | **Yes** |
| **Internal evaluation** | judge the final CPF on the studies it was fitted to | `_run_validation` (S4) | every trained study; a final CPF | CPF, scenarios, observed | verdicts, VPC per study | **none — never fits** | **yes** | the signed acceptance criteria | a failure escalates: "a stage passed on stale values, or stages interact" | orchestrator tests | **Partly** — the judge-only round is a clean unit |
| **External validation** | judge the final CPF on held-out studies | `_run_validation` (S5) | external core-class studies | as above | as above, fasted and fed separately | **none** | **yes** | as above | "not achievable" with no external study — a documented limitation | orchestrator tests | **Partly** |
| **Virtual trial execution** | run a crossover BE trial in silico | `vbe_activities.run_vbe` + `pbpk_domain/vbe.py` + `bioequivalence.py` | a signed S4/S5 gate; a pinned `vbe-crossover` application with every input given | CPF formulations, CV, n, trials, seed | GMR CIs per trial, PoS per metric and jointly, a validation verdict | none | **yes** | the PoS threshold; the F-304 gate against an observed BE study | **never defaults** — a missing input gives `status: NOT_RUN` with a reason | `packages/pbpk-domain/tests/test_vbe.py`, `test_vbe_report.py`, `test_study_bioequivalence.py` (**not `test_bioequivalence.py`**) | **Yes** — the closest thing in the repo to a composable application activity, and the template for the rest |
| **Regulatory evidence generation** | produce the submission package | `package_activities` + `report/*` + `reproducibility.py` | a completed campaign | stage evidence, the CPF, the MAP, results | MAR (MD/DOCX/PDF-A), M15 table, bundle, `rerun_all.R`, `.pksim5`, `package.zip` | none | **yes** (a fresh re-run) | the reproduction passes at 1e-6 **and** the report has no issue | the zip is withheld if either fails | `test_reproducibility.py`, `test_mar.py`, `test_validation_pack.py` | **Yes** |

### 18.1 What would have to change to make these composable

Five of the seventeen are already effectively callable (parameter identification, sensitivity, uncertainty, virtual
trials, evidence generation) and two more nearly so (population variability, identifiability). The blockers for the
rest are structural, not scientific:

1. **A stage is not a value.** `STAGE_PLAN` is a module constant and the stage name is a string compared against
   hard-coded tuples (`FIT_STAGES`, `VALIDATION_STAGES`, `TRAINING_STAGES`, `METABOLITE_STAGE`). There is no
   `Activity` type with inputs, outputs, prerequisites and success criteria.
2. **The round's chain is written longhand**, not assembled from a description — so a new activity means new code in
   `_run_round`, not a new entry in a registry.
3. **`RoundContext` is stage-shaped**: it carries `stage`, `round_index`, `pending_action`, `actions_tried` and
   `phase`. An activity graph would need a node identity and a dependency set instead.
4. **The MAP has no slot for an activity plan** — only `stage_plan`, keyed by the ten fixed stage names.

None of this touches the engine integration, the CPF, acceptance, diagnostics or the governance spine — which is why
§26 lists those as reusable unchanged.

---

## 19. Hypothesis-driven modeling readiness

### 19.1 The loop the specification asks about, mapped onto what exists

> Observation → discrepancy diagnosis → competing hypotheses → evidence assessment → discriminating experiment →
> parameter strategy → deterministic simulation or optimisation → scientific evaluation → hypothesis update →
> next activity

| Step | Exists? | What stands in its place |
|---|---|---|
| **Observation** | **YES** | `evaluate_round` reads the prediction at the observed sampling times and produces AUC / Cmax / tmax / t½ ratios per study, plus IV shape evidence (early geometric-mean ratio, Vss from MRT/AUC moments) |
| **Discrepancy diagnosis** | **YES, deterministic** | `compute_evidence` derives ~16 labels; `diagnose` maps them to a **cause** through `diag_rules.yaml` |
| **Competing hypotheses** | **NO** | A rule fires or it does not. Where several rules match, *all* their actions are collected in ruleset order and tried **one at a time in that order** — an ordered fallback list, not a hypothesis set. There is no object representing two explanations of the same observation, and no way to say which the evidence favours |
| **Evidence assessment** | **PARTIAL** | Evidence exists per *parameter value* (grade A–D, source, plausibility) and is used to decide which member of a non-identifiable pair to fix. It is **not** used to weigh one explanation of a discrepancy against another |
| **Discriminating experiment** | **NO** | Nothing proposes a study, a sampling scheme or an in-vitro measurement that would separate two explanations. The nearest things are the *data requests* the Data room raises (A–D) and the `access_request` artifact — both about getting data that is already known to be needed |
| **Parameter strategy** | **YES, within bounds** | The three filters of §8.2 plus `fix_and_refit`, `identifiable_set`, fit groups and bounds overrides |
| **Deterministic simulation / optimisation** | **YES** | §§6–8 |
| **Scientific evaluation** | **YES** | acceptance tiers, the VPC gate, `assess_fit` findings, the no-regression gate |
| **Hypothesis update** | **NO** | `actions_tried` records what was attempted; nothing records *what was learned* about a candidate explanation. A failed action is simply excluded from the next round's options |
| **Next activity** | **PARTIAL** | The next *action within the stage* is chosen; the next *stage* is fixed |

### 19.2 Representation readiness, item by item

| Required representation | Status | Nearest existing thing |
|---|---|---|
| Hypothesis identity | **NOT FOUND** | the ruleset's `cause` string is the closest — a fixed label, one per rule, with no identity across rounds |
| Supporting evidence | **PARTIAL** | `RoundDiagnosis.evidence` lists the evidence labels that fired — but for a *cause*, not for a hypothesis, and it is not persisted as a claim |
| Contradictory evidence | **NOT FOUND** | — |
| Alternative explanations | **NOT FOUND** | several rules can fire at once and their actions are ordered, but the alternatives are not named as such |
| Assumptions | **PARTIAL** | `MapDocument.split_limitations`, the acknowledged application limitations, the slot state `assumed`, and `Provenance.source_type == "assumed"` — all recorded for the report, none linked to a hypothesis |
| Relevant mechanisms | **SCHEMA ONLY** | `mechanisms/catalog.py` defines `Mechanism` / `Realisation` / `Catalog`, a signature matcher ranked by satisfied signatures, and a checker that refuses an engine name the harvest does not confirm, a bound or start without a source, an unlabelled empirical bound, or a parameter id the registry does not place. **Verified at runtime: `catalog()` returns version 0.1, status UNVERIFIED, 0 mechanisms.** No family file exists, so `Catalog.matching()` can never return anything and the checker passes vacuously. The README is honest: "Content: FS-11 and later rows" |
| Candidate parameters | **YES** | the stage's `fit_candidates` ∩ the CPF's fit policy |
| Evidence-derived bounds | **PARTIAL** | `Plausibility{lower, upper, source}` and `fit_bounds.yaml` (UNVERIFIED, unlocked) propose them from MS-01 §2.2 defaults; `refit.py` records the owner-approved reference-refit bounds (0.1×–10× log for clearances, permeabilities and solubility; ±1.5 log units linear for logP). The `source` is free text that nothing verifies |
| Proposed experiments | **NOT FOUND** | data requests A–D ask for data, never for an experiment designed to discriminate |
| Expected scientific observations | **NOT FOUND** | the validation projects' `expected/EXPECTED_RESULTS.md` files are *test* expectations written by a generator, not model predictions |
| Rejection / acceptance criteria | **YES, for the model** | the acceptance tier, the VPC gate, the \|PE\| rule, `assess_fit` findings — all per *model*, none per *hypothesis* |
| Experiment results | **YES** | every round's metrics, GoF series, fit outcome and verdicts are persisted |
| Hypothesis status | **NOT FOUND** | — |
| Scientific decision history | **YES, and strong** | the change ledger (every parameter change and the verdicts it moved), the per-round records with action and rationale, the stage notes naming which candidates the diagnosis could and could not use, the audit chains, the artifact history with diffs, and the influence map (structural from the MAP, plus S6 sensitivities) |

### 19.3 The honest summary

**The product implements the right-hand half of the loop very well and the left-hand half not at all.** From
"observation" through "scientific evaluation" it is thorough, deterministic, bounded and auditable. What is missing is
everything that makes the loop *scientific reasoning* rather than *rule-following*: a hypothesis as an object,
competing explanations, evidence weighed between them, and an experiment proposed to tell them apart.

**The project knows this.** The `docs/plans/2026-12-11-fitting-strategist-design.md` work — approved 2026-12-11, rows
FS-10 to FS-27 — is precisely an attempt to build the missing half: a mechanism catalogue with signatures
(FS-10/FS-11), computed evidence signals (FS-12, merged), identifiability inside the loop (FS-17, merged), structure
variants (FS-14), a **fitting plan model with a code generator** (FS-18), AI drafting of that plan from the literature
with code checks (FS-19), the signed plan carried in the MAP with amendments (FS-20), a plan runner with **ranked
alternatives, stepwise fitting and a tie-break** (FS-21), **five stop classes** (`data_missing`, `not_expressible`,
`not_identifiable`, `needs_decision`, `run_problem`) each naming the structure needed and its evidence (FS-22), a new
**"selection" data role** kept apart from final validation (FS-23, in progress), and **MS-01 v2** (FS-24). The owner's
recorded decision for it reads: *"a generated fitting plan, signed in the MAP, supersedes 'the owner's approval at
each step': the owner approves once at the plan and at every amendment; inside the plan the campaign runs alone, with
evidence"* and *"never silently wrong"*.

An external architect should treat FS-10…FS-27 as **the product owner's own answer to §§19–21** and read
`docs/plans/2026-12-11-fitting-strategist-design.md` (526 lines) and `-plan.md` (715 lines) before proposing a
different one. At this commit: FS-10, FS-12, FS-17, FS-23 and FS-28 are merged; FS-13 is running; FS-11, FS-14…FS-16,
FS-18…FS-22 and FS-24…FS-27 are approved and waiting.

### 19.4 The twenty-one builder gaps the project has already named

§19.3 says the project knows what is missing. It knows it **by number**: the fitting-strategist inputs
(`docs/research/fitting-strategist/2026-12-11-brainstorm-inputs.md:184-204`) carry a gap register G1–G21, each with
the code location that makes it a gap. It is the most useful single list in the repository for scoping a
next-generation layer, and this document reproduces it in full because an external architect cannot see it:

| Gap | What is missing | The code reason, as the register states it |
|---|---|---|
| **G1** | Biologics (large molecules, FcRn, target-mediated disposition) | `is_small_molecule: True` hard-coded (`snapshot/builder.py:565`) |
| **G2** | Biliary clearance | not supported (`feasibility.py:216-218`) |
| **G3** | Tubular secretion | `elim.renal.ts_clspec` **has no binding** (`process_bindings.py:19-20`) **but is a stage candidate** |
| **G4** | Transporters | Michaelis–Menten kcat fittable; Hill and vesicular placeable but **not fittable**; none can be added by the campaign |
| **G5** | Regional absorption | segment-specific permeability and colon-off only via OSP import, not fittable (no simulation-level path) |
| **G6** | Partition and cellular permeability method | **no switch executed**; only Rodgers-Rowland + PK-Sim Standard in the harvested catalogue |
| **G7** | Kidney clearance process | placeable, not fittable |
| **G8** | DDI | buildable, **never fitted or judged**; no S6 DDI template |
| **G9** | Pharmacogenomics | via the upload only; intermediate metabolisers not expressible; no per-phenotype expression scaling |
| **G10** | Formulations | no table, Lint80 or zero-order release; **only Weibull fittable** |
| **G11** | Routes | oral and IV only |
| **G12** | Populations | no renal-impairment population |
| **G13** | Specific binding (e.g. digoxin ATP1A2) | placeable, **not a fit candidate** |
| **G14** | Campaign actions | **only `fit` and `fix_and_refit` executed**; branch, switch and switch_algorithm chosen but not run (§12.5, B14) |
| **G15** | Evidence signals | secondary peak, accumulation, distribution shape and fed signals **never computed** (§25.2 B1) |
| **G16** | Stepwise fitting | **each fit replaces the fitted set**; no accumulation |
| **G17** | Optimiser | always BOBYQA; the multi-start is sized for 40 evaluations against 200 in the spec |
| **G18** | Identifiability | no sensitivity analysis before choosing; correlation checks never fed back |
| **G19** | Food effect | `food.fed_solubility_factor` **has no PK-Sim path** |
| **G20** | Harvested names | the golden catalogue comes from **4 models only**; a new structure needs its names harvested from the engine first |
| **G21** | Structures only MoBi can build | not supported; the intended behaviour is to stop as "not expressible (needs MoBi)", closed after biologics (§6.6) |

Three of these — **G3, G13 and G19** — are the same shape of defect and worth stating plainly: *a parameter the stage
plan lists as a fit candidate that the builder cannot place or fit*. G19 is the one this document can show end to end:
`food.fed_solubility_factor` is an S3 candidate (`STAGE_PLAN["S3"]`), has no engine binding (§9.2), and its diagnostic
rule `fed_solubility` can never fire (B1) — so it is unreachable by three independent routes at once.

### 19.5 The design the owner approved, and what is built of it

`docs/plans/2026-12-11-fitting-strategist-design.md` (526 lines, **approved by the owner 2026-12-11**) is the
product's own answer to §§19–21, and the design's opening diagnosis matches this document's findings almost line for
line: *"Only parameter fits run… Half the curve evidence is never computed… Fits replace rather than add… The
strategist never thinks… The rules miss real cases… Metformin needs what S2 cannot do."*

**The thirteen decisions the owner recorded** (§5 of the design) are the constraints any competing proposal must
answer:

1. **A pre-approved plan.** "Inside it, the campaign runs alone, with evidence" — this **supersedes** "the owner's
   approval at each step"; the owner approves once at the plan and again at every amendment.
2. **No silent dead end.** Outside the plan the strategist *names the structure it thinks is needed*, backs it with
   evidence, and waits for a signed MAP change.
3. **The plan is generated**, not typed by hand, and reviewed and signed before the campaign.
4. **"Never silently wrong" is a hard rule**: every stop says what is missing; every value has a physiological
   justification and a source.
5. Gaps G1–G20 are design scope.
6. **Knowledge sources:** the delivery (frozen readings), the rules, the literature frozen per lookup and checked by
   code, and a qualified OSP model whose structure becomes the plan's first alternative.
7. **Trust is earned on a case library run on real PK-Sim**, with held-out cases and a no-regression rule.
8. **The tie-break is signed in the plan**: independent support first, then fewer fitted parameters, then carry both
   into validation on **"selection"** studies that are *not* counted as final validation, then stop and report both
   with how far apart their predictions are.
9. **Order:** the shared core first, proven on metformin; then type-specific gaps (DDI and pharmacogenomics → renal →
   biliary → formulations and routes → biologics).
10. Approach 2 — "a plan-driven strategist **on top of** the existing engine" — over extending the ruleset in place
    (rejected because "it keeps the pattern that made the patching") or rebuilding the campaign (rejected because "it
    discards qualified, locked machinery").
11. The first proof is the OSP metformin model rebuilt and refitted on its own published data.
12. Tie-break data gets its own **"selection"** role.
13. A bound with no physiological limit is a **cited empirical range, labelled** (e.g. EMA 2018's 10-fold for CYP,
    30-fold for transporters); a person's own bound is a signed plan amendment.

**What the design would replace** is stated in its own table: `diag_rules.yaml` "stops deciding" (its rules become
mechanism-catalogue signatures or are dropped with a reason), `fit_bounds.yaml`'s ranges become catalogue bounds with
sources, `strategist.py`'s first-rule choice is replaced by the plan runner, **every action the plan can choose is
executed** ("an unexecutable action is a stop, never a re-simulation of the same model" — G14/B14), and MS-01 becomes
**v2** with a migration rule already decided: MAPs signed under v1.4 keep the old loop until re-signed, after which
the old loop is removed "so two deciders never run side by side".

**Build state at this commit** (`docs/plans/FS_TRACKER.md`, 29 rows): **done** — FS-01 (case schema and validator),
FS-02/02b (cases C101, C102, C113, C114 extracted and frozen), FS-05 (five OSP tier-1 cases), FS-08 (p2–p5 origins:
all four generated, so all four are *product test cases*, never evidence of fitting quality), **FS-10** (the mechanism
catalogue's schema, loader and checks — *"catalog 0.1 header only, UNVERIFIED (content is FS-11)"*, which is why §19.2
finds zero entries), **FS-12** (evidence signals, with a **new locked ruleset `evidence_signals.yaml` 0.1**),
**FS-17** (sensitivity and identifiability inside the loop — merged, but note §20's finding that the activity has no
caller), **FS-23** (the selection role, running), **FS-28** (acceptance everywhere: this is what produced
`2026.3-draft` and **MS-01 v1.4.1**); **running** — FS-13 (harvest the core names, G20); **approved and waiting** —
FS-11, FS-14 … FS-16, FS-18 … FS-22, FS-24 … FS-27.

**The benchmark** (`docs/plans/FS_FITTING_STRATEGIST.md`) is three tiers: tier 0 build fidelity (exists — 15 OSP
library models, of which **5 pass tier 0 today**), tier 1 OSP re-fit cases (a model's fitted values reset and hidden,
the library's values the answer key), tier 2 published-paper cases built **through the product's normal intake, never
by writing the CPF directly**. Coverage is tracked case × scenario in
`docs/research/fitting-patterns/coverage.md`: 24 published cases approved, and the gaps the owner's targeted search
(FS-09) closed — PGx, renal and hepatic impairment had **zero** cases before it. Hold-out is **1 in 4**, the owner
picks which, and generated data is scored separately and "never counted as evidence of fitting quality".

---

## 20. Parameter intelligence readiness

Seventeen capabilities, each with the interface that exists today and what a new layer would have to add.

| # | Capability | Status | Existing interface | Gap |
|---|---|---|---|---|
| 1 | **Discover valid engine parameter identifiers** | **READY** | `pbpk_domain.parameters` over `registry.yaml` (51 rules, 104 characterized ids); `pbpk_domain.catalog` over the harvested `catalog.json` (95 dimensions, 31 PK parameter names, 9 process types, 18 selection-naming observations); `pksim_paths.pksim_parameter_path` (6 harvested path shapes); `slots/catalog.yaml` (one slot per PK-Sim input) | Discovery is **by lookup in harvested tables, not by querying a live model.** `getAllParameterPathsIn` is used *to produce* the harvest, not at run time |
| 2 | **Retrieve current values and model defaults** | **READY** | `CPF.get/require`; the engine's `read_parameters` option → `parameters.json` with `{value, unit, base_value, base_unit}`; `read_back_values` stores what PK-Sim calculated per round with its stage and round; the slot state distinguishes `matched` / `assumed` / `empty` / `to_be_fitted` / **`default`** | — |
| 3 | **Understand parameter definitions and units** | **READY** | the registry's `storage`, `builder_unit`, `physical_bounds`, `origin`; `parameter_units.to_storage_unit` (8 families, with the bound↔unbound inversion for `fu` and a "looks like a percentage" refusal); `units.py` for comparison units | there is no human-readable *definition* per parameter — the label is the PK-Sim name |
| 4 | **Determine parameter scope** | **READY** | `EngineBinding.building_block` (Compound / Individual / Formulation / Protocol / Simulation / ExpressionProfile) and `.route`; the registry's `placement` (`model` / `reference` / `process`) | — |
| 5 | **Identify shared parameters across simulations** | **READY** | by construction — one CPF value per parameter, and `fit_spec` emits `paths[{simulation, path}]` listing every simulation that shares it | — |
| 6 | **Retrieve scientific evidence for a parameter** | **READY** | `Provenance.evidence` → the EVIDENCE artifact at that version; the evidence register's conflicts and coverage; grades A–D | retrieval is per *value*, not per *question* |
| 7 | **Propose starting values** | **READY** | the CPF's current value clamped into bounds; Latin-hypercube multistart sampling; a DERIVED parameter deliberately starts from PK-Sim's own calculation | nothing proposes a start *from evidence* at fit time — the start is whatever assembly chose |
| 8 | **Propose scientifically justified bounds** | **PARTIAL** | `fit_bounds.yaml` (v0.2, UNVERIFIED, **unlocked**) proposes from MS-01 §2.2 defaults; the plan validator refuses inverted or implausible bounds and *acknowledges* bounds wider than the default; a measured `fu` is flagged; `refit.py` records owner-approved reference bounds; the GFR ceiling is computed per compound from the engine's own kidney read | the `source` on a `Plausibility` is free text nothing checks; there is no bound derived from a cited measurement's uncertainty |
| 9 | **Assess sensitivity and identifiability** | **PARTIAL** | the engine's `sensitivity` task; `campaign/identifiability.identifiable_set` and `profile_flat`; `assess_fit`'s `HIGHLY_CORRELATED` / `POORLY_DETERMINED` / `AT_BOUND`; the Hessian correlation matrix keyed by CPF ids | **`identifiability_activities.py` — the module that would run this *inside* the loop — has no caller outside its tests.** Today identifiability is assessed only *after* a fit, from the Hessian |
| 10 | **Respect fixed parameters** | **READY** | `ParameterStatus.FIXED`; `_fittable_candidates`; `userLocked` plan choices; D-36's CPF-vs-MAP guard | — |
| 11 | **Propose estimation groups** | **PARTIAL** | `FitGroup` is fully implemented end to end — CPF model, MAP record, spec generation with factor-bound narrowing, the R free-vector optimiser, a known-truth golden test, and `reason` + `split_source` required | **a person chooses the group; nothing proposes one.** The split source (e.g. in-vitro fractions metabolised) exists as evidence but is not read to suggest a grouping |
| 12 | **Generate valid PI configurations** | **READY** | `build_fit_spec` — the strongest single interface in the system for this purpose. Pure, validating, refuses rather than guesses, and the exact spec that ran is exported with the results | — |
| 13 | **Receive optimiser results** | **READY** | `pi_result.json` → `FitStartOutcome` / `FitRoundOutcome` with estimates, SD, CV, CI, correlations, `ci_error`, convergence, evaluations, and per-group factors | — |
| 14 | **Interpret boundary hits and convergence failures** | **READY** | `assess_fit` produces the findings; `fit_signals` carries `at_bound`, `correlated_pairs` and `starts_agreement` into the **post-fit** diagnosis; three ruleset rules act on them (`parameter_at_bound` → escalate, `non_identifiable_pair` → `fix_and_refit`, `multiple_optima` → `switch_algorithm DEoptim`); a missing CI is interpreted as evidence of non-identifiability | — |
| 15 | **Propose further experiments** | **NOT FOUND** | — | §19.2 |
| 16 | **Preserve parameter provenance** | **READY** | `Provenance{source_type, reference, run, supersedes, method, evidence}` on every record; `supersedes` names the exact prior CPF version and id; PK-Sim's `ValueOrigin` constrained to harvested enums with the human label kept in the description; the change ledger; write-once artifact versions | — |
| 17 | **Produce approved native model changes** | **READY** | a fit produces a new CPF version; every snapshot is regenerated from it; S7 emits `.pksim5` projects per simulation via PK-Sim itself; the bundle is hash-manifested and re-run-verified at 1e-6 | `.pksim5` generation has not yet run in a real campaign (§6.5) |

### 20.1 What is safe through existing deterministic code, and what needs an adapter

| Operation | Safe today | Why |
|---|---|---|
| Read any parameter's definition, unit, bounds, placement, path and binding candidates | **Yes** | pure functions over locked, harvested, characterization-pinned tables |
| Read a parameter's current value, provenance, grade and uncertainty | **Yes** | the CPF is a frozen pydantic document |
| Read what PK-Sim itself calculated for a parameter in a given round | **Yes** | the `read_parameters` engine option and the read-back store |
| Build a valid PI configuration for any permitted target | **Yes** | `build_fit_spec` validates and refuses |
| Run a fit, a simulation, a population, a sensitivity analysis or a batch | **Yes** | the engine port, with hash verification both ways |
| **Change a parameter value** | **No — and deliberately so** | only an engine estimate or a signed human decision writes the CPF. An intelligence layer must *propose*, exactly as the agents do |
| **Add a parameter outside the registry** | **No** | the registry is locked and SME-governed; an unknown id has no placement and cannot be built |
| **Fit a target outside the stage's candidate list** | **No** | the three filters of §8.2. A new target means amending `STAGE_PLAN` (a locked file) and the diagnostics ruleset |
| **Query a live model's parameter tree at run time** | **Needs an adapter** | `getAllParameterPathsIn` is used only to produce the harvest; there is no engine task that returns a model's parameter tree on demand. `run_job.R`'s `read_parameters` returns *named* paths, not a listing |
| **Run a profile likelihood** | **Needs an adapter** | `profile_flat` exists as a pure function and `identifiability_activities.py` would build the jobs, but nothing calls it; and `run_pi.R` refuses any CI method other than the Hessian |

---

## 21. Dynamic orchestration readiness

| # | Capability | Status | Evidence / what exists | Reuse verdict |
|---|---|---|---|---|
| 1 | Application-aware workflow generation | **NOT FOUND** | `STAGE_PLAN` is a module constant identical for every project; `APPLICATION_SUPPORT` says what the campaign *does* with an application, it does not change what runs | **Missing** |
| 2 | Reusable activity composition | **NOT FOUND** | §18 — no activity type, no registry; the round's chain is longhand | **Missing** |
| 3 | Conditional activity selection | **PARTIAL** | the only conditionality is `plan_stage`'s three outcomes: `absent` (the MAP does not plan it), a `skip_reason` (nothing trains it), or run. Plus the five-way kind dispatch | **Extend** |
| 4 | Dependency management | **NOT FOUND** | the stage order *is* the dependency model; nothing declares prerequisites | **Missing** |
| 5 | Parallel scientific activities | **PARTIAL** | parallelism exists **inside** a round — fit starts and VPC populations in a `ThreadPoolExecutor`, sized by `fit_workers`, with a measured 75.9× speed-up on 47 cores. **No two stages ever run at once** | **Extend** — the engine-level machinery is proven |
| 6 | Sequential calibration | **IMPLEMENTED** | the stage sequence S1 → S2 → S3 → SM is exactly this, including S2's rule not to re-fit S1's clearance | **Reuse** |
| 7 | Multi-study calibration | **IMPLEMENTED** | one spec over every gated scenario of a stage; SJ over every internal study with equal study weights | **Reuse** |
| 8 | Backtracking | **NOT FOUND** | an action that fails is excluded from the next round's options; the CPF is never rolled back to try a different path. The **no-regression gate** re-judges earlier stages but does not undo them | **Missing** |
| 9 | Scientific hypothesis branching | **NOT FOUND** | §19 | **Missing** |
| 10 | Model checkpointing | **PARTIAL** | per stage: `_persist` writes stage evidence "even across a pause for a signature", and the `resume` blob records the request, CPF, completed stages and the escalated stage. **No within-stage checkpoint — a stopped fit cannot continue, by design** | **Extend** |
| 11 | Rollback | **PARTIAL** | every CPF version is immutable and addressable, so the *data* to roll back to exists; `resolve_escalation(action="accept_best")` keeps the best round's CPF. There is **no operation that rewinds a campaign to an earlier CPF and continues** | **Extend** |
| 12 | MAP versioning | **IMPLEMENTED** | DRAFT → SIGNED, `revise()` sets `supersedes_sha256`, `invalidates_prior_campaigns`, full artifact history with diffs, and D-14 for signed deviations | **Reuse** |
| 13 | Scientific review gates | **IMPLEMENTED** | the MAP signature before any run; the S4/S5 evaluation signature before S6; signed escalation decisions; signed S5 feedback choices; the final-CPF acceptance (in the Temporal path) | **Reuse** |
| 14 | Independent validation | **IMPLEMENTED** | the frozen split, judge-only S4/S5 stages, D-15 blinding, the real-data rule | **Reuse** |
| 15 | Controlled agent tool execution | **IMPLEMENTED** | `run_tool_loop` with validating submit tools, turn caps, repeat limits and a spend guard; the strategist's permitted-action constraint; the complete agent-run ledger | **Reuse** — but note the strategist's own step is not logged (§13.6) |
| 16 | Resource and iteration limits | **IMPLEMENTED** | per-stage time budgets from the signed MAP with their source recorded; round caps; `BudgetTooSmallError` before a fit that cannot fit; engine timeouts per task; `fit_workers`; the agent spend cap | **Reuse** |
| 17 | Scientifically justified stopping criteria | **IMPLEMENTED** | eight signed escalation triggers; ten escalation reasons; `SKIPPED` with a documented limitation; "not achievable" for absent external data; the VPC escalation ("no fit action addresses variability") | **Reuse** |
| 18 | Evidence-driven escalation | **IMPLEMENTED** | `diagnose_round` escalates rather than inventing an action; `_decide_pairs` escalates when neither source of a non-identifiable pair is more reliable; every escalation carries its evidence, causes and the actions tried | **Reuse** |

### 21.1 Reuse summary

**Reusable unchanged (9):** sequential calibration, multi-study calibration, MAP versioning, review gates,
independent validation, controlled agent execution, resource limits, stopping criteria, evidence-driven escalation.
**Needs extension (5):** conditional selection, parallel activities, checkpointing, rollback, and the two
parallelism/branching halves of the above.
**Missing entirely (5):** application-aware generation, activity composition, dependency management, backtracking,
hypothesis branching.

The pattern is consistent: **everything about governing and bounding a run exists and is strong; everything about
*shaping* a run from the question is absent.**

---

## 22. Application-aware user experience readiness

### 22.1 What a user can do today, screen by screen

| Required action | Where | Status | Routes / endpoints / components |
|---|---|---|---|
| **Select a modeling application** | Data room → Question → "Confirm the applications in Decisions" | **IMPLEMENTED** | `brief.qoi.applications` over the 19 APP codes; an agent drafts from the proposal's words and a person confirms. Each application's fate is shown at signing: `runs` / `campaign` / `partial` / `not_supported` with the code's own reason |
| **Define scientific objectives** | the question card | **IMPLEMENTED (prose)** | objective, context of use, regulatory agencies, model risk |
| **Enter product and formulation details** | the room's product and formulation sections; Inputs → slot review | **IMPLEMENTED** | products with roles and strengths; CPF formulations with release models; the dose card with the salt/base basis |
| **Configure clinical studies** | the room's Clinical Study Design and Simulation Scenarios sections; Inputs → Studies | **IMPLEMENTED** | arms, routes, doses, food state, meals, demographics, analysis set, subject exclusion by hand with a reason |
| **Upload evidence** | Start, the room, the project library, "+ Add data" in the sidebar at any step | **IMPLEMENTED** | `POST /projects:initiate`, `…/dataroom/uploads`, `…/client-data`, `…/library` |
| **Define populations** | Inputs → Populations and individuals (the room proposes, Inputs confirms) | **IMPLEMENTED** | population, sex, age range, weight, height, share of women, meal template |
| **Specify regulatory expectations** | the question card (agencies) + the ICH M15 ratings → the acceptance tier | **IMPLEMENTED** | influence, consequence, tier, each with a reason; a rating kept against the agent's suggestion needs the person's reason |
| **Review extracted data** | the room's section rail, the source drawer, the printable evidence report; Review & sign's review table | **IMPLEMENTED** | every input with its source, quote, grade, flags, who supplied it, filters, and exclude-with-a-reason |
| **Review the MAP** | the MAP screen (`PlanCanvas`) | **IMPLEMENTED** | the plan, inputs used, the estimation plan, the validation plan, applications, credibility, model risk, and the changes since signing — one tab at a time |
| **Approve parameters and hypotheses** | Review & sign → the estimation plan | **PARTIAL** | **parameters: yes** — every numeric parameter fixed or estimated, with bounds, and a validator that refuses inverted or implausible ones. **Hypotheses: there are none** (§19) |
| **Monitor model development** | the Run screen → `CampaignMonitor` | **IMPLEMENTED** | tabs Stages · Fit · Rounds · Feedback · Prediction · Report and delivery; status, engine identity, the fixture and TEST-ONLY labels, the waiting decision, GoF plots, the change ledger, the influence map |
| **Inspect intermediate results** | the Rounds and Fit tabs; the history page | **IMPLEMENTED** | per-round metrics, the action taken, model sets, predicted-vs-observed series, fit estimates with CIs |
| **Intervene during calibration** | the escalation banner and the review inbox | **PARTIAL** | a person may **retry / accept the best round / abort**, each signed; and at S5 choose limitation / learn / new evidence / stop. **A person cannot add a fit parameter, change a bound, or redirect a stage mid-run** — the 2026-12-09 walkthrough records exactly this limit: "The escalation offers Retry the stage, Accept the best round, or Abort the stage (each signed); none adds a fit parameter" |
| **Review final model credibility** | Review & sign → credibility; the MAR | **IMPLEMENTED** | model risk, the budget split as signed, the limitations (including the brief's stated assumptions), the acceptance criteria with the stricter internal target |
| **Export native models** | the Run screen → Report and delivery | **PARTIAL** | `GET /campaigns/{id}/package` and `…/package/{artifact}`; the zip is withheld unless the reproduction passed. `.pksim5` projects are generated by PK-Sim itself but **have not yet been produced in a real campaign** |

### 22.2 The frontend seams a new layer would use

| Seam | Rule, and where it is enforced |
|---|---|
| **One API client** | `apps/web/lib/api.ts` is the **only** module permitted to call `fetch` — enforced by `tests/architecture/test_web_client.py`. Routes are typed by path from the generated `paths` type, so an unknown route does not compile |
| **Generated types** | `apps/web/lib/api-types.ts` (24 582 lines) is generated from `docs/api/openapi.json` and checked with `--check` in `npm run typecheck`; a stale type fails CI |
| **One read/write discipline** | `lib/hooks.ts` provides `useResource` / `useMutation` with an explicit staleness contract; only `lib/hooks.ts` may import the typed read helper |
| **Problems are never hidden** | the `Live<T>` type obliges a page to show the problem and **never** substitute sample data; a write is never retried |
| **Gate logic as pure functions** | `lib/run-plan.ts:89-120` reproduces the server's start gate in words — plan unreadable / no MAP / unsigned / pending deviations / stale / no staged inputs / list unreadable / a campaign under way — mirroring `run_guard` |
| **Session handling is server-side** | `proxy.ts` refreshes tokens near expiry, 401s API calls and redirects pages without a session, sends role-less sign-ins to `/no-access`, and **overwrites the `authorization` header on every `/api/*` request with the person's own token, whatever the browser sent** |

### 22.3 How application-specific entry points could integrate without redesign

Three facts make this cheaper than it looks:

1. **The application is already a first-class, versioned, signed object.** `MapApplication{template,
   template_version, inputs}` pins a template *by version*, and `TemplateInput.never_default` already forces the
   person to supply what must not be defaulted. A new application is a new YAML template plus the steps its `steps:`
   list names — the schema, loader, validator, review panel and MAP integration already exist.
2. **The review surface is already application-aware.** Review & sign shows each of the brief's applications with what
   the campaign will do with it, and `review.py` already knows which template may be *added* to which application
   codes (`_ADDABLE = {"vbe-crossover": ("APP-11", "APP-14")}`) and renders a suggestion panel per template.
3. **The dynamic-form problem is already solved once.** The VBE panel renders inputs from
   `analysis_templates/vbe-crossover.yaml` — kinds `formulation`, `variability`, `integer`, `number`, `fraction`,
   `limits`, `text`, `be_summary` — with `never_default` items shown as missing until given. A second template needs
   no new UI mechanism.

**What would have to be added:** nothing in the UX layer. The gap is entirely behind it — the S6 steps that a
template's `steps:` list names (§17.1).

### 22.4 The web application, inventory

**38 pages** (`app/**/page.tsx`, 2 470 lines of page code) and **274 TS/TSX modules**. The pages, by area: the three
product screens (`dataroom`, `map`, `run`) plus `dataroom/report`; the kept surfaces `projects/[id]` (199 lines),
`inputs`, `library`, `history` (259), `members`, `settings`, `compounds[/compound]`, `campaigns[/campaignId]`,
`agent-activity[/runId]`, `plan` (2 lines — a redirect); the portfolio (`projects`, `projects/start`, `work`,
`review`, `help`, `account`); auth (`signin`, `signed-out`, `no-access`); and **10 admin pages**
(`admin`, `/companies[/tenantId]`, `/keys`, `/limits`, `/models`, `/people`, `/pipeline`, `/system`, `/usage`).

**Components, by folder** (files · lines): `kit/` 25 · 2 103 (the design system: `Table`, `SortableTable`, `Dialog`,
`SidePanel`, `Chart`, `Proposal`, `Reason`, `StepBlocked`, `StepWaiting`, `ValuePanel`, `SourcePeek`,
`StatusIndicator`, `ReadOnlyNotice`, `LiveRegion`…), `inputs/` 18 · 5 588, `delivery/` 16 · 4 897, `dataroom/`
17 · 3 846, `admin/` 11 · 2 196, `start/` 6 · 1 071, `plan/` 7 · 1 297 (`PlanCanvas`, `D3Dag`, `Diagrams`,
`SignPanel`, `RiskAndBudget`, `Changes`), `review/` 5 · 1 132 (`EstimationPlan`, `ValidationPlan`, `Credibility`,
`Applications`, `ReviewTable`), `campaign/` 10 · 944 (`CampaignMonitor`, `EscalationBanner`, `EscalationPopup`,
`Feedback`, `Vbe`, `RunStart`, `FixtureChip`, `WhenStartWaits`), `client/` 3 · 978, `shell/` 6 · 586, `library/`
4 · 648, `portfolio/` 5 · 363, plus `brief/`, `records/`, `project/`, `projects/`, `members/`, `system/`, `evidence/`
(`Digitizer`), `dataplan/`, `auth/`, and 8 at the root (`StepUpDialog`, `RunCampaignButton`, `EscalationDecision`,
`PackageDownloads`, `FoldError`, `AutoRefresh`, `Nav`, `Providers`).

**`lib/` is 30 422 lines, of which `api-types.ts` is 24 582** (generated). The hand-written remainder is small and
load-bearing: `inputsWork.ts` (1 619), `words.ts` (1 377 — the product's wording in one place), `api.ts` (297, the
only fetcher), `dataroom.ts` (291), `hooks.ts` (290), `run-plan.ts` (165, the start gate mirrored), `start.ts`,
`types.ts`, `plan.ts`, `oidc.ts`, `reads.ts`, and 20 smaller modules (`freshness.ts`, `abilities.ts`, `reasons.ts`,
`may-change.ts`, `step-up.ts`, `screens.ts`, `rated-risk.ts`, `review.ts`, `tableView.ts`, `tableSort.ts`, …).

**The dependency list is deliberately short** (`package.json`): `next` ^16.4.6, `react` ^19.1.0, `react-dom`,
`@tanstack/react-query` ^5.59.0 and `plotly.js-dist-min` ^3.0.0 — **and nothing else**. This confirms the §4.3
contradiction from the other side: there is no Zustand, no AG Grid, no Ketcher, no form library and no component
library. **State is React Query plus component state; there is no global store.** The `D3Dag` component draws the plan
graph without a graph library.

---

## 23. Existing integration contracts

### 23.1 Data and artifact relationships

```mermaid
erDiagram
  TENANT ||--o{ PROJECT : owns
  TENANT ||--|| AUDIT_CHAIN : "audit.jsonl (hash-chained, append-only)"
  PROJECT ||--o{ DOCUMENT : "P0 · quotable pages, withdrawable"
  PROJECT ||--|| BRIEF : "P1 · 36 fields, each with a citation + FieldStatus"
  PROJECT ||--|| REQUIREMENTS : "P1 · from UNVERIFIED templates"
  PROJECT ||--|| FEASIBILITY : "P1 · what the builder cannot produce"
  PROJECT ||--o{ EVIDENCE : "P2 · one artifact per item, a version per decision"
  PROJECT ||--o{ ACCESS_REQUEST : "P2 · paywalled papers"
  PROJECT ||--o{ DATASET : "P2/P3 · observed data WITH ITS ORIGIN"
  PROJECT ||--o{ CLIENT_SUBMISSION : "P3 · the delivery + its delivery map"
  PROJECT ||--o{ DISSOLUTION : "P3 · canonical profiles"
  PROJECT ||--|| CPF : "P4 · THE SYSTEM OF RECORD"
  PROJECT ||--|| STUDY_CATALOG : "P4"
  PROJECT ||--|| READINESS : "P4 · the S0 verdict"
  PROJECT ||--|| MODEL_PLAN : "P5 · the canvas"
  PROJECT ||--|| MAP : "P5 · THE SIGNED PLAN"
  PROJECT ||--o{ CAMPAIGN : "P6 · by reference, in the runner's own store"
  PROJECT ||--o{ MEMBERSHIP : "single-owner rule, audited"
  PROJECT ||--o{ SIGNATURE : "bound to a record's sha256"
  PROJECT ||--o{ AGENT_RUN : "run.json + steps.jsonl"

  DOCUMENT ||--o{ EVIDENCE : "quoted by (page + verbatim quote)"
  DOCUMENT ||--o{ DATASET : "read from"
  EVIDENCE ||--o{ CPF_PARAMETER : "Provenance.evidence = id@version"
  DATASET ||--o{ OBSERVED_PROFILE : "times + values + spread + LLOQ"
  DISSOLUTION ||--o{ CPF_FORMULATION : "Weibull t50/shape/lag, or particles"

  CPF ||--o{ CPF_PARAMETER : contains
  CPF ||--o{ FIT_GROUP : "members, factor bounds, reason, split_source"
  CPF_PARAMETER ||--o| ENGINE_BINDING : "where it lives in a PK-Sim snapshot"
  CPF_PARAMETER ||--o| FIT_POLICY : "stages, bounds, scale"
  CPF_PARAMETER ||--o| PLAUSIBILITY : "a HARD ceiling on fitting"
  CPF_PARAMETER ||--o| UNCERTAINTY : "set when FITTED (Hessian)"
  CPF_PARAMETER ||--|| PROVENANCE : "source, reference, run, supersedes, method, evidence"

  MAP ||--o{ MAP_PARAMETER : "the SIGNED parameter table (+ grade)"
  MAP ||--o{ MAP_STUDY : "class, score, INTERNAL/EXTERNAL/SUPPORTIVE"
  MAP ||--o{ MAP_SCENARIO : "34 fields -> one simulation"
  MAP ||--o{ MAP_STAGE_PLAN : "candidates, branches, budget, max_rounds"
  MAP ||--|| MAP_ACCEPTANCE : "the criteria VERBATIM (D-35)"
  MAP ||--o{ MAP_APPLICATION : "template pinned BY VERSION + inputs"
  MAP ||--o| MAP_RISK : "ICH M15 ratings and WHY"
  MAP ||--o{ MAP_FIT_GROUP : "as signed"
  MAP ||--o| MAP_SIGNATURE : "binds content_sha256"
  MAP ||--o| MAP : "supersedes_sha256 (D-14)"

  CAMPAIGN ||--o{ STAGE_OUTCOME : "status, rounds, findings, escalation reason"
  STAGE_OUTCOME ||--o{ ROUND_RECORD : "context, result, evaluation, diagnosis, choice"
  ROUND_RECORD ||--|| SNAPSHOT : "regenerated from the CPF EVERY round"
  ROUND_RECORD ||--o| FIT_ROUND : "spec + N starts"
  FIT_ROUND ||--o{ FIT_START : "estimates, SD, CV, CI, correlations, ci_error"
  ROUND_RECORD ||--|| EVALUATION : "AUC/Cmax verdicts vs the SIGNED criteria"
  ROUND_RECORD ||--o| VPC : "100 individuals, >= 80 % coverage"
  SNAPSHOT ||--|| ENGINE_JOB : "sha256-verified in AND out"
  ENGINE_JOB ||--|| ENGINE_MANIFEST : "engine_id, image_digest, sessionInfo, warnings, stderr tail"
  ENGINE_MANIFEST ||--o{ OUTPUT_FILE : "name, uri, sha256, size"
  CAMPAIGN ||--o{ CHANGE_LEDGER : "every parameter change + the verdicts it moved"
  CAMPAIGN ||--o| PACKAGE : "MAR, M15 table, bundle, rerun_all.R, .pksim5"
  PACKAGE ||--|| BUNDLE_MANIFEST : "hashes every file; itself hashable and signable"
  PACKAGE ||--|| REPRO_REPORT : "fresh-engine re-run, numeric tables cell-by-cell at 1e-6"

  ARTIFACT_VERSION }o--o{ ARTIFACT_VERSION : "derived_from -> computed, recursive staleness"
```

### 23.2 The relational schema — present, migrated, and largely unused

**Status: IMPLEMENTED as a schema, NOT FOUND as a live data path.** Four migrations
(`services/api/migrations/0001_core.sql` … `0004_part11_records.sql`, 353 lines) define **16 tables**. The API's
only use of them is the Part 11 mirror; the sole importer of the database layer is the unused Temporal path's
`campaign_store.py`. So a complete relational model was designed, migrated and then **bypassed by the file store**
described in §3.5. An architect should read this schema as *the data model the product intended*, which is often a
better statement of intent than the file layout that replaced it.

| Table | Migration | Holds | Notable constraints |
|---|---|---|---|
| `tenants` | 0001 | `slug`, `tenancy_mode` | CHECK `saas-pooled` / `cro-silo` / `onprem-single` — the three profiles of assumption A4 |
| `users` | 0001 | `oidc_subject`, `printed_name`, `email` | unique per `(tenant_id, oidc_subject)`; 0004 drops `email NOT NULL` because "a sign-in token may carry no email" |
| `engine_images` | 0001 | `digest`, `engine_id`, `snapshot_versions int[]`, `status`, `qualified_contexts text[]` | CHECK `BUILT` / **`QUALIFIED`** / `RETIRED`. **`QUALIFIED` is a legal value that nothing ever sets** (§6.10); `qualified_contexts` defaults `'{}'` and is never written. No columns for `benchmark`, `software_versions`, `catalog_sha256`, `platform`, `sbom_ref` or `golden` |
| `model_versions` | 0001 | `compound_name`, `snapshot_sha256`, `parent_sha256`, `snapshot_schema_version`, `engine_image_id`, `status`, `object_key`, `validation jsonb` | CHECK `DRAFT`/`EVALUATED`/`LOCKED`/`SUPERSEDED`/**`QUARANTINED`**; unique per `(tenant, snapshot_sha256)`. A trigger `protect_model_version_content()` **refuses any change to `snapshot_sha256`, `object_key`, `snapshot_schema_version` or `tenant_id`** — "model version content is immutable; create a new version" — and allows a `LOCKED` or `SUPERSEDED` row to move only to `SUPERSEDED`. Deletes are rejected outright |
| **`parameter_provenance`** | 0001 | `locator jsonb`, `value`, `unit`, `source_type`, `citation jsonb`, `conditions jsonb`, `justification`, `state`, `proposed_by`, `decided_by`, `supersedes_id` | CHECK `source_type IN (InVitro, Publication, Database, ParameterIdentification, Assumption, Internal, Allometry, Calculated)`; `state IN (PROPOSED, ACCEPTED, REJECTED)`; `proposed_by` is "user id or agent_run id"; `supersedes_id` self-references. **And a governance control expressed as a database constraint:** `CHECK (source_type <> 'Assumption' OR length(coalesce(justification,'')) >= 50)` — an assumption cannot be stored without at least 50 characters of justification |
| `runs` | 0001 | `task`, `options_hash`, `seed`, `engine_image_digest`, `status`, `manifest_key`, `requested_by` | **a unique index `runs_memo` on `(tenant, model_version, task, engine_image_digest, options_hash, coalesce(seed,-1))`** — memoisation as a schema constraint, the relational twin of `MemoEngine` |
| `signatures` | 0001 | `signer_id`, `printed_name`, `meaning`, `signed_at`, `record_type`, `record_id`, `record_sha256`, `auth_method` | CHECK `meaning IN (Authored, Reviewed, Approved, QA Released)`; append-only trigger; `REVOKE UPDATE, DELETE, TRUNCATE`. 0004 widens `record_id` to `text` because "signed records are named by the platform (a MAP id, `<campaign>-<stage>` …), not by UUIDs" |
| `audit_events` | 0001 | `seq`, `occurred_at`, `actor`, `action`, `resource_type`, `resource_id`, `before`, `after`, `reason`, `request_id`, `prev_hash`, `row_hash` | PK `(tenant_id, seq)`; append-only trigger **and** a TRUNCATE trigger; `REVOKE`. The same row-hash chain as the file trail (§15.4) |
| `campaigns` | 0002 | `campaign_ref`, `question_id`, `compound_name`, `map_id`, `engine_image_id`, `budget_seconds`, `seed`, `status`, `current_stage`, `cpf_start_sha256`, `final_cpf_sha256` | CHECK `RUNNING`/`COMPLETED`/`ESCALATED`/`REJECTED` — note it has **no `AWAITING_SIGNATURE`**, which the local runner does return (§12.6) |
| `campaign_stages` | 0002 | `stage`, `status`, `budget_seconds`, `max_rounds`, `summary jsonb` | CHECK `RUNNING`/`PASSED`/`ACCEPTED`/`ESCALATED`/`ABORTED`/`FAILED` — note **no `SKIPPED`**, although `STAGE_STATUS` in the contracts has it and skipping with a documented reason is core to MS-01 |
| **`campaign_rounds`** | 0002 | `round`, `cpf_before_sha256`, `cpf_after_sha256`, `action jsonb`, `diagnostics jsonb`, `metrics jsonb`, `verdict`, `model_version_id` | append-only trigger; `REVOKE`; unique per `(tenant, stage, round)`. **This is the round record of §12 as a table** — and the natural home for the strategist's choice that today is logged nowhere (§13.6) |
| `escalations` | 0002 | `reason_code`, `evidence jsonb`, `options jsonb`, `decision jsonb`, `decided_by`, `decided_at` | — |
| `deviations` | 0002 | `map_id`, `kind`, `rationale`, `decided_by`, **`signature_id` → `signatures(id)`** | append-only trigger; `REVOKE`. The relational form of D-14 |
| `agent_runs` | 0003 | `agent`, `campaign_id`, `provider`, `model`, `status`, `input_tokens`, `output_tokens`, `cost_usd numeric(12,6)`, `budget jsonb`, `summary jsonb` | CHECK `RUNNING`/`COMPLETED`/`INCOMPLETE`/`REFUSED`/`LLM_UNAVAILABLE`. The comment names `"strategist"` as an expected `agent` value |
| `agent_steps` | 0003 | `seq`, `kind`, `content jsonb`, `usage jsonb` | CHECK-free but documented `assistant` / `tool_use` / `tool_result` / `decision`; append-only trigger; `REVOKE`; unique per `(tenant, run, seq)` |
| `proposals` | 0003 | `parameter_id`, `value`, `unit`, `citation jsonb`, `status`, `decided_by`, `decided_at` | CHECK `PROPOSED`/`ACCEPTED`/`REJECTED`. Deliberately **not** trigger-protected: "proposal decisions are applied with an UPDATE guarded at the application layer" |

**Which tables anything actually writes**, verified by grepping every SQL statement and ORM mapping outside the
migrations and tests: **four** — `audit_events`, `signatures`, `tenants` and `users`, all by `modeler_storage/part11.py`
(614 lines) and `audit.py` in raw SQL. The ORM (`modeler_storage/db/models.py`, 122 lines) maps seven —
`tenants`, `users`, `campaigns`, `campaign_stages`, `campaign_rounds`, `escalations`, `deviations` — and its only
consumer is `CampaignRepository`, reached from `modeler_orchestrator/campaign_store.py`, which
`campaign_activities._campaign_store()` returns **`None`** for unless a database is configured. **`model_versions`,
`parameter_provenance`, `runs` and `engine_images` have no writer at all.**

**Row-level security** is applied to 14 of the 16 tables (all but `tenants` and `engine_images`), each with
`ENABLE` **and `FORCE ROW LEVEL SECURITY`** plus a `tenant_isolation` policy on
`current_setting('app.tenant_id')::uuid` for both `USING` and `WITH CHECK`. As §3.6 notes, the API does not
currently take this path, so RLS is configured and unexercised.

**Four observations for a next-generation layer:**

1. **`parameter_provenance` is §20 as a table.** It already models locator, value, unit, source type, citation,
   conditions, justification, proposal state, who proposed it (user *or agent run*), who decided, and what it
   supersedes. A parameter-intelligence layer would not need a new data model — it would need this one connected.
2. **`campaign_rounds` is §12 as a table**, including `action` and `diagnostics` as JSON. The strategist's choice,
   which §13.6 records as logged nowhere, has a column waiting for it.
3. **Two enumerations have already drifted** from the code that replaced them: `campaigns.status` lacks
   `AWAITING_SIGNATURE` and `campaign_stages.status` lacks `SKIPPED`, both of which the running system produces.
   Anything that revives these tables must reconcile them first.
4. **The strongest governance control in the whole repository is here, not in Python**: a database CHECK that an
   assumption carries ≥ 50 characters of justification. It is unreachable today because nothing writes the table.

**`[DOC≠CODE]`** `packages/project-model/src/modeler_project/store.py:15` promises `artifact_versions` and
`artifact_edges` tables. **Neither exists in any migration** — the artifact store is file-only. **PLANNED.**

### 23.3 HTTP surface, by domain

OpenAPI 3.1.0 · 184 paths · 203 operations · 682 schemas · pinned byte-for-byte by
`tests/architecture/test_openapi_contract.py` (re-verified during this inspection: identical).

| Domain | Ops | Representative operations |
|---|---|---|
| System | 4 | `GET /health` (unauthenticated), system status, the project doctor, engine check |
| Projects, read model, portfolio | ~20 | `POST /api/v1/projects:initiate` · `GET /api/v1/projects` · `GET …/{id}` · archive/restore · members |
| Brief / Start | 18 | brief read and field writes, the document library, the client data request |
| **Data room** | 25 | `POST …/dataroom/run` · `…/settle` · `…/decisions/{id}` · **`POST …/dataroom/publish`** (the signed Send) · the printable report |
| Client data / delivery / intake | 41 | uploads, readings, `…/client-data/{sid}:map`, 23 mounted `…/delivery/*` routes incl. mapping approve/reject |
| Evidence and datasets | 16 | propose, decide, conflicts, coverage, access requests, value reuse |
| Inputs (P4) and slots | 12 | `POST …/inputs:assemble` · `PUT …/inputs/choices` · `GET …/slots` · `POST …/slots/{id}/choose` · `POST …/slots:verify` |
| **Plan / MAP (P5)** | 19 | `GET …/plan:view` · **`POST …/plan:sign`** · deviations · applications · the estimation plan |
| **Campaigns and escalations** | ~14 | **`POST /api/v1/projects/{id}/campaigns`** · `…/questions/{qid}/campaign:prepare` · `GET /api/v1/campaigns/{id}` · `GET …/package` · `GET …/package/{artifact}` · `GET /api/v1/escalations` · `…/escalation:resolve` · `…/escalation:decide` *(Temporal, see §12.8)* · `…/deviations` |
| Signatures | 2 | `GET/POST /api/v1/projects/{id}/signatures` |
| Runs (direct engine) | 2 | `POST /api/v1/runs` · `GET /api/v1/runs/{id}/results` |
| Model versions, M15 | 2 | `POST /api/v1/model-versions/preview` · `POST /api/v1/m15/validate` |
| Admin console | 29 | companies, people, keys, limits, models, pipeline, usage, system |

### 23.4 Service interfaces (the stable seams)

```python
# L1 — the engine port.  packages/run-contracts/src/modeler_contracts/ports.py
EngineRun = Callable[[EngineJob], EngineManifest]

class EngineFactory(Protocol):
    def __call__(self, *, command: str, engine_id: str, image_digest: str) -> EngineRun: ...

def engine_factory() -> EngineFactory: ...      # resolves the "modeler.engines" entry point

# L1 — the campaign runner port (the API's only door to execution)
class CampaignRunner(Protocol):
    def start(self, request: CampaignRequest) -> str: ...
    def resolve_escalation(self, *, campaign_id: str, stage: str, action: str, ...) -> None: ...

# L3 — the artifact store
class ProjectStore(Protocol):
    def put_version(self, version: ArtifactVersion) -> None: ...      # write-once; a rewrite raises
    def versions(self, kind: ArtifactKind, artifact_id: str) -> list[ArtifactVersion]: ...
    def append_approval(self, approval: Approval) -> None: ...        # append-only, under flock
    def put_blob(self, data: bytes) -> str: ...                       # content-addressed, write-once
    def audit(self, event: AuditEvent) -> None: ...

# L3 — the audit mirror (an external anchor; raising STOPS the file append)
class AuditMirror(Protocol):
    def record(self, *, tenant_id: str, seq: int, row_hash: str, event: dict) -> None: ...

# L4 — the strategist's only seam
class StrategistDecider(Protocol):
    def propose(self, ctx: StrategyContext) -> StrategistProposal | None: ...

def decide(ctx: StrategyContext, *, decider: StrategistDecider | None = None,
           log_step: Callable[[dict], None] | None = None) -> StrategistChoice: ...
# never returns an action outside ctx.permitted_actions

# L6 — the step-up verifier
class StepUpVerifier(Protocol):
    def verify(self, user_id: str, password: str, second_factor: str) -> bool: ...
```

### 23.5 Scientific computation function signatures

```python
# Build an executable model from the CPF
build_from_cpf(cpf: CPF, subjects: ..., scenarios: ..., *, snapshot_version: int | None = None)
    -> tuple[Snapshot, BuildReport]
build_stage_snapshot(cpf, map_scenarios, *, stage: str, skip_unbuildable: bool = False) -> StageSnapshot

# Generate the plan
generate_map(*, compound, cpf, studies, split, objective, context_of_use, food_effect_in_question,
             model_risk, engine_image_digest, software_versions, seed=1, campaign_budget_seconds=3600,
             diagnostics_ruleset_version=None, meal_template=..., sampling_end_h=None, system=None,
             applications=(), internal_target_pe=None, grades=None, risk_assessment=None) -> MapDocument
cpf_differences(doc: MapDocument, cpf: CPF) -> list[str]                 # the D-36 guard
stage_coverage(map_doc: MapDocument, stage: str) -> StageCoverage

# Split the data
classify(study: StudyRecord) -> StudyClass
information_score(study: StudyRecord) -> float
split_studies(studies, question: QuestionOfInterest | None = None) -> SplitResult

# Fit
build_fit_spec(cpf, fit_ids, simulations, *, bounds_override=None, algorithm="BOBYQA",
               max_evaluations=200, seed=1, scaling="log", equal_study_weights=False, system=None) -> dict
apply_fit_estimates(cpf, estimates, *, stage, run=None, note=None, uncertainty=None) -> CPF
plan_multistart(request: FitRoundRequest) -> MultistartPlan          # 4..32 starts; raises BudgetTooSmallError
assess_fit(...) -> FitAssessment                                      # AT_BOUND, MULTIPLE_OPTIMA, …

# Judge
nca(times, concs, *, terminal_min_points=3, terminal_points=None,
    integration="linear-up/log-down") -> NcaResult
gmfe(predicted, observed) -> MetricResult
evaluate(comparisons, *, model_risk, ruleset=None, internal_target_pe=None) -> AcceptanceReport
diagnose(residuals, *, stage, stage_candidates, stage_branches, actions_tried, fit=None) -> Diagnosis

# Identifiability
identifiable_set(candidates, *, sensitivities, correlations, min_sensitivity) -> tuple[str, ...]
choose_fixed(a: str, b: str, signed: Mapping[str, MapParameter]) -> FixChoice | str   # str = a reason to escalate

# Package
assemble_bundle(bundle_id, campaign, files, *, numeric_paths=None,
                engine_image_digest="", software_versions=None) -> BundleManifest
verify_reproduction(manifest, original, rerun, *, pk_tol=1e-6) -> ReproReport
generate_rerun_script(manifest: BundleManifest) -> str
```

### 23.6 Event and job schemas

```python
@dataclass
class EngineJob:
    job_id: str; tenant_id: str; task: str            # one of the 8 RUN_TASKS
    inputs: list[EngineInput]                          # name (bare), uri, sha256
    outputs_uri: str
    options: dict[str, Any] = field(default_factory=dict)
    timeout_s: int = 600

@dataclass
class EngineManifest:
    job_id: str; status: str                           # SUCCEEDED | CANCELLED
    engine_id: str; image_digest: str                  # "ospsuite-12.4.4" | "software-fixture:<name>"
    started_at: str; finished_at: str
    inputs: dict[str, str]                             # name -> sha256
    outputs: list[OutputFile]                          # name, uri, sha256, size_bytes
    warnings: list[str]; engine_info: dict[str, Any]   # ospsuite_version, r_version, platform, sessionInfo()
    stderr_tail: str                                   # last 4000 chars

@dataclass
class CampaignRequest:
    campaign_id: str; tenant_id: str; compound: str; map_id: str
    cpf_uri: str; cpf_sha256: str
    map_uri: str = ""; map_sha256: str = ""            # the SIGNED MAP; its scenarios drive every build
    observed_uri: str = ""; observed_sha256: str = ""
    system_uri: str = ""; system_sha256: str = ""
    stages: list[str] = <CAMPAIGN_STAGES>
    stage_budgets_seconds: dict[str, int] = {}
    max_rounds_per_stage: int = 4
    seed: int = 1
    signature_timeout_days: int = 14
    cycle: int = 1                                      # the S5 feedback cycle

@dataclass
class RoundContext:
    campaign_id, tenant_id, stage, round_index, cpf_uri, cpf_sha256
    pending_action: str | None                          # the action chosen LAST round, applied now
    actions_tried: list[str]
    pending_bounds_override: dict[str, list[float]] | None
    deadline_seconds: float; seed: int
    map_uri, map_sha256, observed_uri, observed_sha256, system_uri, system_sha256
    phase: str = ""                                     # "" the main pass | "postfit" the re-simulation
    fit_signals: dict | None = None                     # at_bound, correlated_pairs, starts_agreement
    cycle: int = 1

@dataclass
class FitRoundRequest:
    round_id, tenant_id, base_spec_uri, base_spec_sha256
    parameters: list[FitParameterBounds]                # name, lower, upper, log_scale
    simulations_per_evaluation: int
    evaluations_per_start: int
    seconds_per_simulation: float                       # "from the engine benchmark on the target hardware"
    cores: int
    budget_seconds: int = 3600; reserved_seconds: int = 900
    seed: int = 1
    model_inputs: list[EngineInput] = []                # the .pkml files the spec names
```

### 23.7 Interface stability

| Interface | Stability | Note |
|---|---|---|
| `EngineRun` / `EngineJob` / `EngineManifest` | **STABLE** | the narrowest and best-tested seam; one callable, one JSON file |
| `docs/api/openapi.json` | **STABLE and pinned** | byte-compared in CI; the web types are generated from it |
| The CPF model | **STABLE in code, STALE as published** | the pydantic model is locked; **`schemas/cpf.schema.json` is out of date and unguarded** (§9.2) |
| `MapDocument` | **STABLE** | with explicit hash backwards-compatibility for signatures already given |
| `build_fit_spec` and the PI spec | **STABLE** | the spec that ran is exported with the results |
| `ProjectStore` / `Workspace` | **STABLE** | write-once, computed staleness, one writer per kind |
| `CampaignRunner` | **STABLE** | but only the local implementation is wired |
| Temporal workflows and activities | **EXPERIMENTAL / INCOMPLETE** | a strict subset; SJ, S6 and S7 hard-SKIP |
| `…/escalation:decide`, `…/deviations` | **INACCESSIBLE and unsafe as written** | §12.8 — no principal, a password in the body, no audit record; 503 in practice |
| `HttpObjectStore` (presigned engine I/O) | **BUILT, NOT WIRED** | the worker hard-codes the local store |
| `identifiability_activities` | **BUILT, NOT WIRED** | no caller outside tests |
| `cpf/binding.bind` | **BUILT, NOT WIRED** | no production caller; `build_from_cpf` never takes a `Catalog` |
| Postgres `artifact_versions` / `artifact_edges` | **PLANNED** | promised in `store.py:15`, in no migration |

### 23.8 Sanitized HTTP request and response examples

Every router answers through one envelope (`responses.py`): `{"data": …, "errors": [{code, message, location}],
"meta": {api_version, request_id, timestamp}}`. The escalation routes are the documented exception ("they carry no
envelope, as before — the owner's choice of 2026-10-08").

```http
POST /api/v1/projects/{project_id}/campaigns            → 202 CampaignStarted
{"compound": "Example-A", "cpf_uri": "file:///…/prep/cpf.json", "cpf_sha256": "<64 hex>",
 "map_id": "MAP/main", "map_uri": "file:///…/prep/map.json", "observed_uri": "file:///…/prep/observed.json",
 "model_risk": "high", "question": "<the question of interest>",
 "stages": ["S0","S1","S2","S3","SM","SJ","S4","S5","S6","S7"],
 "stage_budgets_seconds": {"S0": 288, "S1": 5760, "S2": 5760}}
← {"campaign_id": "camp_<32 hex>", "status": "RUNNING", "status_url": "/api/v1/campaigns/camp_<32 hex>"}
   409 when a campaign is already running · 422 when a run-integrity gate refuses (§5.3)
```

```http
PUT /api/v1/projects/{project_id}/plan/fits/perm.intestinal          → 200 Envelope<PlanPage>
{"stages": ["S2"], "lower": 1e-08, "upper": 0.001, "scale": "log",
 "reason": "0.5x-2x of the in-vitro value; PK-Sim calculates the start"}
← the whole plan page, including the live validator's violations:
  {"data": {"plan": {...}, "violations": [{"id": "fit-candidate:perm.intestinal", "severity": "warning",
     "rule": "fit-candidate", "target": "perm.intestinal", "message": "…", "acknowledged": null}],
     "blocking": 0, "diff": [{"kind": "fit", "target": "perm.intestinal", "from": "not estimated",
     "to": "fitted in S2 [1e-08, 0.001] log", "by": "<user id>", "reason": "…", "status": "APPLIED"}]},
   "errors": [], "meta": {"api_version": "v1", "request_id": "<uuid>", "timestamp": "…"}}
```

```http
POST /api/v1/projects/{project_id}/dataroom/publish                  → 200 Envelope<RoomPublished>
{"reason": "A first model to start from", "intent": null}
← 409 NOT_READY with every blocker first (§5.2 step 4), else a step-up challenge, then the publication record
```

```http
POST /api/v1/projects/{project_id}/signatures                        → 201 SignatureCreated
{"record_type": "map", "record_id": "<project_id>/MAP/main", "record_sha256": "<64 hex>", "meaning": "Approved"}
← {"signature_id": "<uuid>", "signed_by": "<printed name>", "record_sha256": "<64 hex>",
   "auth_method": "oidc:loa2", "manifestation": "<printed name> · Approved · 2026-12-09T18:06:59Z"}
   403 when the step-up is missing or stale (acr/auth_time) · 409 when the record is already signed
```

```http
POST /api/v1/campaigns/{campaign_id}/stages/S2/escalation:resolve    → 200 EscalationResolved  (no envelope)
{"action": "retry", "note": "<why>", "studies": [], "beyond_cap": "", "evidence": null}
   action ∈ retry | accept_best | abort | approve | learn | new_evidence
   "evidence" (the S5 "new evidence" path) is {parameter, value, unit, reference}
← {"campaign_id": "…", "stage": "S2", "action": "retry", "status": "RUNNING", "note": "…",
   "remaining_stages": ["S2","S3","SM","SJ","S4","S5","S6","S7"],
   "signature": {"signature_id": "<uuid>", "manifestation": "…"}}
```

```http
POST /api/v1/runs                                                    → 202 Envelope<RunAccepted>
{"snapshot_uri": "s3://…/snapshot.json", "snapshot_sha256": "<64 hex>", "task": "simulate",
 "options": {"export_pkml": true}, "resource_class": "standard"}
GET  /api/v1/runs/{run_id}/results                                   → 200 RunOutputs | RunSeries
← {"run_id": "…", "individual_id": 0, "path": "Organism|PeripheralVenousBlood|Example-A|Plasma (Peripheral Venous Blood)",
   "series": [{"time": 0.0, "value": 0.0}, {"time": 1.0, "value": 3.254684}]}
```

**`GET /api/v1/campaigns/{id}` → `CampaignRecord`** is the monitor's whole state in one object, and the most useful
single read for a new layer: `id`, `project`, `compound`, `question`, `status`, `currentStage`, `cycle`, `modelRisk`,
`internalTargetPe`, `budgetSeconds`, `elapsedSeconds`, `deployment`, **`engine: {kind, command}`** (the fixture tell),
`engineValues` (what PK-Sim itself calculated, per round), **`realData: {<scope>: RealDataSummary}`** where
`RealDataSummary` is `{label, real, judged, byOrigin, notReal, notEvaluable, passable}`, `observedOrigins`,
`stages: [StageRecord{stage, label, status, notes, rounds: [RoundRecord]}]`, and per round
`{round, cycle, action, verdict, findings, aucGmfe, cmaxGmfe, studies, groups, modelSet, vpc, realData}`; then
`gof` / `gofByStage`, `ledger` (the change ledger), `influence`, `feedback` / `feedbackPending`, `prediction`,
`package` and `resume`.

### 23.9 The complete HTTP operation inventory

203 operations. §23.2 groups them; this is the list an integrator needs, by tag, with the project prefix written `…`
for `/api/v1/projects/{project_id}`:

- **System (4)** · `GET /health` (unauthenticated) · `GET …/system` · `PUT …/system` · the project doctor.
- **Projects, read model (≈20)** · `POST /api/v1/projects:initiate` · `POST /api/v1/projects` · `GET /api/v1/projects`
  · `GET …` · `POST …:archive` · `POST …:restore` · `GET …/members` · `POST …/members` · `POST …/members:remove` ·
  `GET /api/v1/proposals` · `GET …/compounds/{compound}/cpf` · `PUT …/compounds/{compound}/cpf` · `GET …/studies` ·
  `POST …/studies`.
- **Brief / Start (18)** · `GET|PUT …/brief` · `POST …/brief:extract` · `POST …/brief:from-dataroom` ·
  `POST …/brief/items:remove` · `POST …/brief/questions/{id}` · `GET|POST …/documents` ·
  `GET …/documents/{sha256}/pages/{page}` · `…/figures` · `…/raw` · `POST …/documents/{sha256}:tag` · `:withdraw` ·
  `:restore` · `GET …/library` · `GET …/agent-runs` · `GET …/agent-runs/{run_id}`.
- **Data room (25)** · `GET …/dataroom` · `GET|POST …/dataroom/uploads` · `GET|POST …/dataroom/run` ·
  `GET …/dataroom/run/estimate` · `POST …/dataroom/run:resume` · `PUT …/dataroom/question` ·
  `POST …/dataroom/decisions/{id}` · `POST …/dataroom/settle` · `POST …/dataroom/entered` · `…/entered/withdraw` ·
  `POST …/dataroom/studies/{id}/exclusions` · `PATCH …/dataroom/requests/{id}` · **`POST …/dataroom/publish`** ·
  `GET …/dataroom/publication` · `GET …/dataroom/readings` · `…/readings/{sha}:accept` · `:reread` ·
  `…/readings/{sha}/corrections` · `…/readings/{sha}/diff` · `GET …/dataroom/files/{sha}` · `…/pages/{page}.png` ·
  `…/parts/{part}` · `POST …/dataroom/import-existing`.
- **Client data, delivery, intake (41)** · `GET /api/v1/client-data/template.xlsx` · `GET|POST …/client-data` ·
  `GET …/client-data/request.xlsx` · `POST …/client-data/{sid}:read` · `:triage` · `:map` ·
  `GET …/client-data/{sid}/sheets/{sheet}` · `:classify` · `GET …/client-review` · `:confirm` · `:finish` ·
  `:reopen` · `:select` · `POST …/delivery:run` · `GET …/delivery` · `GET …/delivery/source` ·
  `GET …/delivery/vocabulary` · `POST …/delivery/mappings:propose` · `GET …/delivery/mappings/{id}` · `:approve` ·
  `:edit` · `:reject` · `POST …/delivery/regions:exclude` · `:restore` · `POST …/delivery/values:assign` ·
  `GET …/delivery/subjects/{type}/{subject}` · `/impact` · `/spot-check` (GET and POST) · `:draw` · `:choose` ·
  `:confirm` · `:dispose` · `:enter` · `:link` · `:override` · `GET …/reading-queue` · `…/{item}:again` ·
  `POST …/documents:read-for-data` · `POST …/dissolution/{profile}:propose`.
- **Evidence and datasets (16)** · `GET|POST …/evidence` · `POST …/evidence/{id}:decide` · `:choose` · `:correct` ·
  `POST …/evidence:research` · `POST …/evidence:published-model` · `GET …/literature-run` ·
  `POST …/access-requests/{id}:fulfil` · `POST …/datasets` · `…/{id}:decide` · `:study` · `:overlay` ·
  `POST …/datasets:digitize` · `GET|POST …/value-reuse`.
- **Inputs and slots (12)** · `GET …/inputs` · `POST …/inputs:assemble` · `PUT …/inputs/choices` ·
  `POST …/inputs:propose-identity` · `POST …/formulations/{name}:release-model` · `:particles` · `GET …/slots` ·
  `POST …/slots/{id}/choose` · `POST …/slots:verify` · `GET …/requirements` · `PUT …/requirements/{id}` ·
  `POST …/requirements:derive`.
- **Plan / MAP (19)** · `GET …/plan` · `GET …/plan:view` · `GET …/plan/review` · `POST …/plan:draft` ·
  `POST …/plan:rebase` · `POST …/plan:read-kidneys` · **`POST …/plan:sign`** · `PUT …/plan/structure` ·
  `PUT …/plan/placements/{study}` · `:unlock` · `PUT …/plan/fits/{parameter}` · `:hold` · `:release` · `:remove` ·
  `PUT …/plan/groups/{name}` · `:remove` · `PUT …/plan/layout` · `POST …/plan/proposals/{id}:decide` ·
  `POST …/plan/violations/{id}:acknowledge`.
- **Campaigns, escalations, results (≈14)** · **`POST …/campaigns`** · `POST …/questions/{qid}/campaign:prepare` ·
  `GET /api/v1/campaigns` · `GET /api/v1/campaigns/{id}` · `GET …/package` · `GET …/package/{artifact}` ·
  `GET /api/v1/escalations` · `GET /api/v1/escalations/decision-options` · `…/escalation:resolve` ·
  `…/escalation:decide` *(Temporal; §12.8)* · `…/deviations` *(same)* · `POST /api/v1/runs` ·
  `GET /api/v1/runs/{id}/results`.
- **Pipeline, signatures, M15 (≈15)** · `GET …/artifacts` · `…/{kind}/{id}` · `…/history` · `GET …/audit` ·
  `GET|PUT …/blinding` · `POST …/datasets/{id}:reveal` · `POST …/impact` · `GET …/stale` · `GET …/steps` ·
  `GET|POST …/signatures` · `POST /api/v1/m15/validate` · `POST /api/v1/model-versions/preview`.
- **Admin console (29)** · companies, people, provider keys, limits, agent models and chain, pipeline, usage, system,
  plus `GET /api/v1/me`.

---

## 24. Representative end-to-end project traces

> **No result in this section is invented.** Every number is either (a) recorded in the repository's own validation
> log from a run on real PK-Sim, (b) a stated *expectation* that has never been run — and labelled as such — or
> (c) a schema value. Where the product does not support a stage, the trace says **INCOMPLETE** and stops.

### 24.1 Trace A (preferred shape, **never executed**): oral PBPK with IV disposition and oral absorption calibration

The specification asks for an oral PBPK project containing IV disposition *and* oral absorption calibration. The
repository contains exactly one such fixture: **validation project 3, midazolam IV and oral**
(`validation/projects/03-midazolam-ddi/`, generated by `validation/generator/p3_midazolam_ddi.py`, seed 303).
**It has never been run.** Its campaign section is explicitly a set of expectations "to confirm on the first PK-Sim
run"; only after an approved run do its numbers become a baseline.

| # | Step | What the product does | Status |
|---|---|---|---|
| 1 | **Project definition** | A synthetic sponsor delivers one CDISC transfer. The question: build and verify a midazolam PBPK model on the sponsor's own clinical pharmacology data, then predict oral midazolam exposure under strong CYP3A4 inhibition by itraconazole. Applications **APP-01** (model build and verification) **+ APP-03** (enzyme DDI) | **IMPLEMENTED** |
| 2 | **Client inputs** | 11 files; 10 read; `define.xml` **unsupported** (the reviewer's guide is its readable twin) | **IMPLEMENTED** |
| 3 | **Data ingestion** | SDTM **PC, EX, DM and PP as SAS transport, described by code with no agent asked**. Two studies pooled in one dataset; four analytes; each profile's treatment derived from EX (two products on one occasion); `PCTPTREF` as the occasion (three troughs at time 0); BLQ and NOT DONE samples; one discontinued subject | **IMPLEMENTED** |
| 4 | **Scientific evidence** | MW 325.78, pKa 6.0 (base), **log P 3.1 measured and 2.90 optimised — a conflict a person must settle**, fu 0.031 (literature), B/P 0.66, solubility 0.13 mg/mL at pH 5.0. A second compound's document (itraconazole: MW 705.64, log P 5.66, pKa 3.70, fu 0.002) is present and **must never become midazolam's** | **IMPLEMENTED** |
| 5 | **Data mapping** | Analyte decisions per study, both suggesting **Midazolam**; the others become Supporting Evidence. Treatments from EX: `MIDAZOLAM 1 mg INTRAVENOUS INJECTION`, `MIDAZOLAM 3 mg ORAL SYRUP`, and on day 5 `ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP`. The CRO's NCA is reproduced: **119 of 120 midazolam values reproduced, 1 explained** (one analyst's λz over the last 3 points, as the CSR says). Two **known reading defects** are expected: the room ties the day-5 treatment to the *injection* (wrong — a person must choose the syrup), and `PK_ANALYTE_NOT_IN_DATA` fires because the PP's `ALPHA-HYDROXYMIDAZOLAM` is not PC's `1'-Hydroxymidazolam`, so the metabolite's NCA is not compared | **IMPLEMENTED, with recorded defects** |
| 6 | **Send to the model** | Each arm as it was given: VTX-101 IV as an **infusion over 2 min** (derived from EX's start and end times — *no file's words state it*); VTX-101 oral as an oral solution (PK-Sim's Dissolved form); VTX-102 day 5 as an oral solution **with its co-medication**; VTX-102 day 1 as an oral solution | **IMPLEMENTED** |
| 7 | **Start / brief** | A **recorded trap**: Start's own code reading of the proposal drafts **APP-12 food effect + APP-03** from the itraconazole regimen's words "once daily with food", one *fed* oral scenario, no formulation type ("oral syrup" is not in its words) and **no IV route** ("intravenous injection over 2 minutes" is neither infusion nor bolus to it). A person must remove APP-12, add APP-01, set fasted and solution, and add the IV scenario | **PARTIAL — a person corrects it** |
| 8 | **Inputs (P4)** | Missing after the room: **an elimination pathway** and intestinal permeability. The expected entry is `elim.hepatic.total.plasma_clearance = 5.71 ml/min/kg` (the IV clearance, geometric mean 26.3 L/h, less a negligible renal part, over the CSR's mean weight 76.9 kg) — *the starting value S1 fits*. For a later DDI the clearance would have to be CYP3A4's (`elim.hepatic.CYP3A4.km` / `.kcat`, `elim.hepatic.UGT1A4.km` / `.kcat`, as the OSP Midazolam model carries them) | **IMPLEMENTED** |
| 9 | **MAP generation** | The split: VTX-101 IV → **INTERNAL (S1)**; VTX-101 oral syrup → **INTERNAL (S2)**; VTX-102 oral → **EXTERNAL (S5)**; VTX-102 + itraconazole → **EXTERNAL (S6, DDI, not judged)**. **APP-03 becomes a warning acknowledged into the MAP's limitations: "S6 runs no DDI template".** Other limitations: "Only one IV-SD study" and the single fasted oral dose level | **IMPLEMENTED** |
| 10 | **Agent decisions** | None in the campaign. In intake: the analyte decisions, the treatment-to-product ties, and the log P conflict — every one settled by a person | **IMPLEMENTED** |
| 11 | **Engine parameter selection** | S1 would draw from its 9 candidates ∩ the CPF's fit policy; S2 from its 6 | **IMPLEMENTED** |
| 12 | **PI configuration** | One spec per stage over that stage's gated scenarios | **IMPLEMENTED** |
| 13–16 | **Simulation · optimisation · diagnosis · refinement** | — | **NEVER RUN** |
| — | **Expected campaign (NOT RESULTS)** | S0 PASS once the elimination pathway is entered · **S1 PASS on AUC and t½ (IV CL ≈ 25 L/h, t½ ≈ 2.7 h) — with the IV Cmax possibly escalating**, because the first sample is 3 min after a 2-min injection, a distribution-phase concentration; this is **an open SME question** (`docs/SME_SIGNOFF.md` §1: published models escalate at S1 on a short IV infusion's Cmax with AUC in band) · SM not achievable (one analyte sent) · S2 PASS (oral F ≈ 0.33 from gut wall and liver) · S3 not achievable (no fed or formulation study) · S4 PASS · S5 PASS (VTX-102 day 1) · **S6 not achievable (no DDI template runs)** · S7 package with reproduction passed | **EXPECTATIONS ONLY** |
| — | **The generator's truth, for reference** | IV CL 25.02 L/h, Vss 78.0 L, oral F 0.33 (Fg 0.57, Fh 0.579), ka 3.0 /h, lag 0.12 h; 1′-OH-midazolam from 60 % of CL with CL 60.0 L/h; itraconazole exposure 679 ng/mL inhibiting hepatic CYP3A4 79 % and gut wall 74 % | **synthetic by construction** |

**Why this trace is incomplete, precisely:** steps 13–16 have never been executed, and step 16's DDI prediction —
the project's actual purpose — **cannot** be executed, because `APPLICATION_SUPPORT["APP-03"]` is
`not_supported: "S6 runs no DDI template yet (ddi-cyp3a4-victim is a draft no stage runs)"`.

### 24.2 Trace B (**actually executed on real PK-Sim**): metformin PBBM virtual BE, 2026-12-09

The only project ever driven through the product's own web interface onto real PK-Sim.
Source: `validation/RUNS.md` row 3 and `validation/walkthroughs/2026-12-09-project-1-server.md` (241 lines).

**Environment.** The server (`adt-server`), `main` at `70cd0bf0`, **production mode with Keycloak sign-in**, the
owner signed in. Engine: **the server's own PK-Sim** — ospsuite 12.4.4, R 4.6.1, `Rscript run_job.R`, catalogue
digest `4ae49f74…`. Agents: `anthropic/claude-sonnet-5-5` for A6–A10. Project `t19-project-1-server-2026-12-09`.

| Time (UTC) | Step | Outcome |
|---|---|---|
| 17:39 | Upload via Start-from-proposal | zip + drug "metformin hydrochloride" + a typed Context; lands in the Data room |
| 17:39–17:42 | **Data room run** | **12 files read (1 scanned page by OCR), question card drafted, 11 files sorted, 9 extracted, 7 checked (1 issue), findings written — 3 min 16 s** |
| 17:45–17:53 | Decisions | question card confirmed; applications (PBBM, bridging, virtual BE); **dose basis: salt → 500 mg HCl = 389.93 mg free base**; an MW conflict (165.6 salt vs 129.2 base, *from the same line*) resolved to 129.2 with the reason "the client's own measurement"; analysis set 22; two release Weibull fits (R t50 4.39 min shape 1.09; T t50 3.80 min shape 1.16); media-pH convention; reference solubility "> 300 mg/mL at pH 6.8" used as **a labelled lower bound** (dose number 0.0067) |
| 17:53 | ICH M15 | **influence high, consequence medium → risk high** (1.25-fold, internal \|PE\| ≤ 10 %), each rating with the owner's reason |
| 17:57 | **Send to the model** | signed (step-up): 14 inputs, 2 datasets, reason "A first model to start from" |
| 17:59–18:02 | Inputs | four literature values **rejected with reasons** (a GFR fraction stated as "3.5 × creatinine clearance" twice, an EHC of 0 from a combination-product label, an intestinal permeability misread by 10⁸, a duplicate PubChem pKa); GFR fraction 4.25 entered **as an assumption** with its derivation; population, sex and meal template confirmed; the MW re-entered **with its unit** after a defect blocked readiness; sent again |
| 18:04 | **Kidney read from PK-Sim** | One engine job built both studies' individual (European ICRP 2002, female, 37.86 y, 68.26 kg). **GFR 0.10735 l/min, kidney blood flow 1.12548 l/min, haematocrit 0.41, renal plasma flow 664 ml/min, FF 0.162 → the GFR-fraction ceiling 6.185.** The estimation plan then proposed `elim.renal.gfr_fraction` start 4.25, bounds **[0, 6.185]**, fittable at S1 and S2 |
| 18:06 | **MAP v1 SIGNED** | by the owner, step-up, content hash `71d66018dd8b…` |
| 18:07 | **Campaign** `camp_b0b572fbf1ae477e97b0aecd26564ae4` | **S0 passed · S1 SKIPPED (no IV study) · S2 ESCALATED after 2 rounds** (~39 s recorded elapsed) |

**The S2 rounds, on real PK-Sim** (study HGL-MET-101-R; acceptance: within 1.25-fold at high risk and \|PE\| ≤ 10 %
for the internal studies; the model dosed 389.93 mg free base):

| Round | Action | AUC pred/obs | Cmax pred/obs | t½ pred/obs (min) | AUC GMFE | Cmax GMFE | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | baseline (PK-Sim's **calculated** permeability) | 1336.63 / 3367.21 (0.40) | 2.478 / 8.080 (0.31) | 2101.8 / 416.2 | 2.519 | 3.26 | no pass |
| 2 | **fit `perm.intestinal`** — 32 of 32 starts, agreement 69 %, objective 3.765 | 3704.07 / 3367.21 (**1.1000, PE +10.0 %**) | 7.792 / 8.080 (0.964) | 1416.9 / 416.2 | 1.10 | 1.037 | **no pass: AUC \|PE\| > 10 %** |

`perm.intestinal` was fitted to **6.08e-7 cm/min (95 % CI 4.42e-7 – 8.37e-7)**. The escalation text, verbatim:
*"Round 2: causes none found; actions tried fit perm.intestinal; no permitted action left (no diagnostic rule matched
the round's evidence)"*. **Left at the escalation for the owner; nothing was decided.**

**What this run demonstrates — and this is the most scientifically informative record in the repository:**
the predicted terminal half-life is **3.4× the observed** (5.1× at baseline), so elimination or distribution is wrong
and *the permeability fit compensated for it*. The walkthrough states the consequence plainly: **the GFR fraction was
a fit candidate at S2 within [0, 6.185] and was never tried** (finding T19-M4), because no diagnostic rule matched the
evidence. The escalation offered **Retry the stage / Accept the best round / Abort the stage** — "**none adds a fit
parameter**".

Checker: **PASS 46 · DIFF 7 · MISSING 3 · NOT REACHED 0** (the previous run on the Mac: 41 / 11 / 4).
Value scorer: 1 032 values scored, **0 found, 1 029 "missing rows read under other labels"** — every concentration
read with the right value and time but without the study, analyte and matrix the key joins on.

**Trace B is INCOMPLETE from S3 onward:** S3–S7 are `PENDING`. No report, no package, no `.pksim5`, no virtual BE —
even though APP-14 is the project's purpose and the VBE inputs were supplied at 18:03.

### 24.3 Trace C (**the most recent attempt, blocked before the engine**): the same project, 2026-12-11

`validation/walkthroughs/2026-12-11-project-1-reality-check-rerun.md` — a first-time user walking project 1 through
the web UI only, on deployed `main` @ `3d246b37`, with an **IQ PASS** that morning (locked files 79/79, ospsuite
12.4.4 + parameteridentification 2.2.0, catalogue `sha256:4ae49f74…`, PostgreSQL 16.15, Keycloak 26.7.5).

**The walk stopped at step 6 of 9.** The send was blocked for both arms by *"the dose is missing … the salt's
molecular weight is not known"*, and the room offered no correct way past it — the recorded reasoning is worth
quoting, because it shows the guardrail working and the UX failing at the same time:

> "the first advice is already done; asking the client is pointless (the file has both); the third (dose basis = free
> base) would send 500 mg as the base — **the 28 % overdose T69 exists to stop**."

**Steps 7–9 (Inputs after the send, the MAP and its signature, S0–S2 on PK-Sim) were NOT REACHED; nothing was sent or
signed; real PK-Sim was configured and never used.** Six further findings were recorded, including a BE table that
lost its CSR comparison between two runs of the same files, and negations tagged as pathways ("no hepatic metabolism"
carrying a hepatic-metabolism tag).

### 24.4 Trace D (**the machinery proven, on synthetic truth**): known-truth recovery, 2026-09-24

The one recorded run that completed S0 → S5. From `CHANGELOG.md:17291-17297`: a "true" Aciclovir model (IV, oral
solution, a Weibull tablet) was simulated on PK-Sim to produce the observed profiles; the campaign then started from
a **deliberately wrong** model — intestinal permeability 10× too low, tablet t50 55 min instead of 30 — at **high**
model risk. It **completed in 201 s**: S2 fitted permeability back to **4e-05 cm/min (the truth, exactly)**, S3 fitted
t50 back to **30 min (exactly)**, S4 re-validated every trained study (VPC 100 % each), and S5 judged two external
tablets, a solution and a multiple-dose study as the fasted group, all within 1.25-fold.

The entry's own caveat is the right one to carry forward: **"Synthetic data: this proves the machinery, not clinical
validity."**

### 24.5 What the four traces establish together

| Claim | Established by | Not established |
|---|---|---|
| The S0 → S5 loop runs on real PK-Sim and recovers known parameters exactly | Trace D | that it recovers anything from *real clinical* data |
| A real client delivery can be read, decided, signed and turned into a signed MAP and a campaign on the server's own PK-Sim | Trace B | that it reaches S3–S7 |
| The guardrails fire on real defects rather than passing them through | Traces B and C (the 28 % overdose block, the unit-less MW block, the rejected literature values, the labelled solubility bound) | — |
| The diagnostics ruleset is the binding constraint on calibration, not the engine | Trace B — the fit that *worked* still escalated, and the parameter that would have helped was never tried | — |
| An IV + oral project can be planned correctly end to end | Trace A, steps 1–12 | **anything from step 13 on** |
| A DDI, paediatric, impairment or PGx prediction can be produced | **nothing** | all of it — §17 |

---

## 25. Confirmed gaps, blockers and risks

### 25.1 Consolidated capability matrix

Blocker classes: **SCI** scientific · **REG** regulatory · **ARCH** architectural · **ENG** engine-related ·
**DATA** data-related · **SEC** security · **OPS** operational.
Integration complexity: **L** low (configuration or wiring) · **M** medium (new code in an existing seam) ·
**H** high (new architecture or an SME decision).

| Capability | Status | Source | Scientific relevance | Limitation | Depends on | Reusable? | Complexity | Blocking impact on a next-generation MAP/RUN layer |
|---|---|---|---|---|---|---|---|---|
| CPF as the system of record | IMPLEMENTED | `cpf/models.py`, `cpf/build.py` | foundational | small-molecule only | the parameter registry | **yes, unchanged** | — | **None — build on it** |
| Engine port and job contract | IMPLEMENTED | `runner.py`, `ports.py`, `run_job.R` | foundational | Linux only; a failed run discards its outputs | the qualified image | **yes, unchanged** | — | None |
| PI spec generation and the optimiser layer | IMPLEMENTED | `fit_spec.py`, `run_pi.R` | foundational | Hessian CI only; couples to non-exported PI 2.2.0 internals | PI 2.2.0 | **yes, unchanged** | — | None |
| Acceptance, evaluation, VPC, NCA, metrics | IMPLEMENTED | `acceptance.py`, `evaluate.py`, `vpc.py`, `nca.py`, `metrics.py` | foundational | every threshold UNVERIFIED | the rulesets | **yes, unchanged** | — | None |
| Governance spine (artifacts, audit, signatures, staleness, reproducibility, locks, layers) | IMPLEMENTED | `modeler_project`, `modeler_storage`, `signatures.py`, `reproducibility.py`, `tests/architecture/` | foundational | §25.3 | — | **yes, unchanged** | — | None |
| Deterministic MAP generation and signing | IMPLEMENTED | `campaign/map.py`, `map_artifact.py` | foundational | one generic stage plan | MS-01 | **extend** | M | **The schema has no slot for an activity plan** |
| Stage pipeline + bounded round loop | IMPLEMENTED | `local_runner.py` | foundational | fixed order, no graph, no parallel stages | the MAP | **extend** | H | **The central thing a new layer replaces** |
| Diagnostics ruleset | IMPLEMENTED | `diagnostics.py`, `diag_rules.yaml` | **high** | 20 rules; **5 can never fire**; UNVERIFIED | the ruleset | **extend** | M (code) / H (SME) | **The binding constraint on calibration** (Trace B) |
| Execution of a chosen action | **PARTIALLY IMPLEMENTED** | `campaign_activities.py:222, 439` | **high** | `fit` and `fix_and_refit` run; **`branch`, `switch` and `switch_algorithm` do nothing** (B14, G14) | FS-14 | **extend** | M | **A new layer must execute what it decides; today a structural choice is silently a no-op** |
| Strategist (LLM path) | **BUILT, NOT WIRED** | `strategist.py:171` | medium | no production caller; no `log_step` | per-tenant models | **extend** | L | Wire it, and log it |
| Identifiability inside the loop | **BUILT, NOT WIRED** | `identifiability_activities.py` | **high** | no caller outside tests | FS-17 | **extend** | L–M | Would let the loop know what it cannot determine *before* fitting |
| Mechanism catalogue | **SCHEMA ONLY (0 entries)** | `mechanisms/catalog.py` | **high** | no family file exists | FS-11 | **extend** | H (SME content) | **The missing substrate for hypothesis reasoning** |
| Engine-catalogue binding check | **BUILT, NOT WIRED** | `cpf/binding.py` | medium | `build_from_cpf` never takes a `Catalog` | — | **extend** | L | A silent gap between the CPF and the engine's real capability |
| S6 scenario simulation (new individual / population / genotype / regimen) | **NOT FOUND** | — | **highest** | — | — | — | H | **Eight of nineteen applications depend on it alone** |
| Analysis templates beyond VBE | **PARTIAL** | `analysis_templates/`, `plan.py:286` | **high** | only `vbe-crossover` runs | SME sign-off | **extend** | M | Three DDI applications depend on it |
| PK/PD and biologics | **NOT SUPPORTED** | `feasibility.py:224` | high | refused at the gate | **MoBi or rxode2 — undecided (Q8)** | — | H | Out of scope until Q8 is answered |
| Temporal execution | **BUILT, SUBSET, NOT DEPLOYED** | `campaign.py`, `workflows.py` | low | SJ, S6, S7 hard-SKIP; no regression gate, no feedback cycles, no S6 gate, no memoisation | — | **extend or retire** | M | A decision is needed: finish it or delete it |
| Presigned credential-free engine I/O | **BUILT, NOT WIRED** | `objectstore.py` vs `worker.py:30` | low | the worker hard-codes the local store | deployment | **extend** | L | Required before any distributed engine plane |
| Results → Parquet / Postgres ingestion | **PLANNED (self-declared)** | `activities.py:26-31` | low | the body only logs | — | — | M | None today |
| Engine qualification beyond `BUILT` | **PARTIALLY IMPLEMENTED** | `registration.py`, `engine-image.yml`, `0001_core.sql:23-31` | **REG: high** | no `engine_images` row, no `QUALIFIED`, no QA signature, no CoU scoping, and the schema cannot hold the record | SME/QA process | **extend** | M (code) / H (process) | **The load-bearing hole in any "qualified platform" claim** |
| Benchmark → planner loop | **PARTIALLY IMPLEMENTED** | `benchmark.R` vs `campaign_activities.py:68` | medium | `0.506` is a literal; no table, no committed JSON, no regression gate | — | **extend** | L | New hardware silently inherits the old number |
| MAR signature, M15 influence/consequence capture | **NOT FOUND** | `CONTINUATION_PACKAGE.md:1006` | **REG: high** | the package downloads unsigned | — | — | M | **The first thing a regulator checks** |

### 25.2 Confirmed blockers

| # | Blocker | Class | Evidence | Why it is confirmed |
|---|---|---|---|---|
| **B1** | **Five of the twenty diagnostic rules can never fire.** `diagnose_round` builds `StudyResidual` without ever setting `permeability_shape_off`, `secondary_peak` or `accumulation_off`, and never passes `fed=` to `diagnose`. Dead: `permeability_limited`, `enterohepatic_recycling`, `time_dependent_clearance` (escalate), `fed_solubility`, `gastric_emptying` (escalate). **Consequence: S3 has two live fit rules and no live escalate rule, and `food.fed_solubility_factor` — a listed S3 candidate — can never be chosen** | SCI + ARCH | `campaign_activities.py:1072-1117` vs `diag_rules.yaml` | the evidence fields are never populated, so the rules' conditions are unreachable |
| **B14** | **Three of the five action verbs are chosen but never executed.** `branch` (both of S1's method comparisons), `switch` (Michaelis-Menten) and `switch_algorithm` (DEoptim) set `pending_action`, and nothing applies them: the round rebuilds from the same CPF, simulates the same model and reaches the same verdict, while the action counts as tried. **MS-01's only structural comparison therefore cannot happen, and the ruleset's answer to disagreeing optimiser starts re-runs the same optimiser** | SCI + ARCH | `campaign_activities.py:222, 439`; every `pending_action` reader verified; gap **G14** | read directly at this commit, and recorded by the project itself as G14 |
| **B2** | **The calibration loop cannot add a fit parameter the ruleset does not name, and a person cannot either.** Trace B is the demonstration: a fit that worked still escalated with "no diagnostic rule matched", while the GFR fraction — a legal S2 candidate within [0, 6.185] — was never tried; and the escalation offered only retry / accept-best / abort | SCI | Trace B; `_run_stage`; `escalations.py` decision options | recorded in the product's own validation log as finding T19-M4 |
| **B3** | **S6 simulates nothing the studies did not observe**, so extrapolation — the purpose of most PBPK applications — is absent. Eight of nineteen applications are refused for this one reason | SCI + ARCH | `APPLICATION_SUPPORT`; `campaign/prediction.py` | the code's own reasons say so verbatim |
| **B4** | **The slot agents have no caller in a live Data room.** `run_compound`, `run_adme`, `run_administration`, `run_events` and `run_population` exist, are tested, and are invoked by nothing outside tests; the room's run has the stages read / question / triage / extract / check / write, and the API offers only `GET …/slots`, `POST …/slots/{id}/choose` and `POST …/slots:verify`. **The review queue and the verifier therefore have nothing to work on in a real project** | ARCH | recorded as finding T19-M1 in `validation/walkthroughs/2026-12-09-project-1-server.md`, with the cause read in the code | observed on a live server run |
| **B5** | **Engine qualification stops at `BUILT`** (§6.10) | REG | `registration.py:70-72`; `0001_core.sql:23-31`; `engine-image.yml:137-168` | nothing anywhere sets `QUALIFIED`, and the schema has no columns for most of the record |
| **B6** | **GAMP 5 traceability is half-complete** — 30 of 74 traced requirement ids have no URS entry, and nothing enforces the correspondence (§15.5b) | REG | `docs/validation/requirements.yaml` vs the `req` markers | counted at this commit |
| **B7** | **The MAR is not signed, and M15 influence/consequence is not captured into the table** | REG | `CONTINUATION_PACKAGE.md:1006` | the product's own coverage table lists both as open S7 items |
| **B8** | **Every scientific threshold is UNVERIFIED** — no PBPK SME has signed any acceptance limit, diagnostic threshold, evidence-signal threshold, f2 condition, DDI cut-off, fit bound, slot tolerance or reading checklist (§15.2) | REG + SCI | every ruleset header; `docs/SME_SIGNOFF.md` | stated by the artifacts themselves |
| **B9** | **The published CPF JSON Schema is stale and unguarded** — missing `FitGroup`, `CPF.fit_groups` and `Provenance.evidence`; referenced by no test and not locked. An external consumer validating a current CPF against it would reject a valid document | DATA + ARCH | verified by regenerating the schema during this inspection | direct comparison |
| **B10** | **Seven science rulesets in `modeler_project` declare owner-governed status and are not locked**, so they can change in any pull request without tripping a test — including `source_selection.yaml` (which decides *which value a model input keeps*) and `fit_bounds.yaml` (which proposes fit bounds) | REG | `locked-files.json` vs the files' own headers | the manifest does not list them |
| **B11** | **Two Temporal escalation routes take a password in the body, carry no principal, and write no audit record** — and they are published in the OpenAPI contract (§12.8) | SEC | `escalations.py:99-182`, verified in this inspection | read directly; neutralised only because the dependencies 503 |
| **B12** | **A production deployment pointed at a software fixture will start** — `production_problems()` never calls `engine_kind()` (§6.9) | OPS + REG | `runtime.py:126-138` | the check list contains no engine-kind test |
| **B13** | **The end-to-end journey has never been completed by a user**, and the furthest recent attempt was blocked before the engine (Traces B and C) | OPS | `TRACKER.md` Current focus; the walkthroughs | the project's own statement |

### 25.3 Potential risks (not confirmed blockers)

| # | Risk | Class | Note |
|---|---|---|---|
| R1 | **A signature record that cannot distinguish one factor from two** (§15.5a). The 2026-11-27 deviation is **reverted** and **no mis-recorded signature exists** (checked read-only on the server 2026-12-16; see §15.5a). What remains: `sign_after_step_up` stamps `oidc:loa2` from **`acr` alone**, so the mis-recording recurs silently on the next toggle, and **Keycloak admin event storage is off**, so a flow change leaves no record | REG | the mechanism is unchanged and still absent from `SME_SIGNOFF.md`; the fix (stamp from `amr`) touches a locked file |
| R2 | **PI 2.2.0 internal coupling.** `run_pi.R` overrides the package's non-exported `.runAlgorithm` and `estimateCI`. Compensating controls: the Dockerfile's version assertion and a known-truth golden test | ENG | the authors document the risk in place |
| R3 | **Round-trip evidence lives only in `CHANGELOG.md`.** No `roundtrip.json`, `golden_report.json`, `benchmark.json` or `pi_result.json` is committed; `reference_compare.R` exits 0 on any difference; the reference workflow no longer runs on push | ENG + OPS | a reviewer must re-run CI on Linux to audit it |
| R4 | **A failed engine run discards its outputs** before upload — forensic data from a failed hour-long fit is lost | OPS | only a cancellation preserves partials |
| R5 | **The response-model ratchet covers 14 of 19 routers** — 62 routes (~30 % of the API, five whole feature areas) are outside it, although all 62 *are* typed today | ARCH | a regression in those areas would not be caught |
| R6 | **`analytical_engine.py` writes JSON under a `.pkml` extension** — a file inventory would infer PK-Sim | OPS | the sharpest mislabelling surface in the repository |
| R7 | **"COMPLETED" on the local path precedes any final-CPF acceptance signature** | REG | the Temporal twin awaits it; the local path does not |
| R8 | **An approved artifact that later goes stale reports STALE, not APPROVED** | ARCH | worked around explicitly in two places; a new consumer would have to know |
| R9 | **A project with no recorded owner falls back to "its members may edit"** | SEC | a documented legacy hole |
| R10 | **Correlations are not propagated into S6 prediction intervals** | SCI | stated in the code |
| R11 | **The one-hour goal is a target, not a constraint**, and the planner's seconds-per-simulation is a literal measured once on one machine | OPS | §6.8 |
| R12 | **The "learn" path can move a failed external study into fitting.** Capped at one cycle per class, guardrailed and signed — but the fitting-strategist work has already flagged that it conflicts with the owner's rule and may be retired | REG + SCI | `FS_TRACKER.md`, FS-24 |

### 25.4 Documentation-versus-code contradiction register

Severity reflects the risk to a reader who trusts the document. Twenty-one entries; each was verified against source
during this inspection.

| # | Sev | Documented claim | What the code shows |
|---|---|---|---|
| **D-01** | **High** (was Critical) | `compliance/signatures.py:3-6` (**locked**) and `deploy/keycloak/README.md:11-12`: "both identification components (password and second factor) are re-verified at every signing (21 CFR 11.200)" | The committed realm does require both. But `README.md:14-18` and `deploy/server/keycloak.sh:306-354` implement a **TEMPORARY** operator deviation making the code admin-only, while the flow still returns `acr=loa2` and the signature is stamped `auth_method="oidc:loa2"`. Nothing in the record marks a single-factor signature. **The deviation is reverted and no mis-recorded signature exists** (server checked 2026-12-16, §15.5a); the documentation still says admin-only (T103), and `acr`-only stamping remains |
| **D-02** | **High** | `docs/validation/requirements.yaml:7` (locked URS): "Version 2 covers every id the tests trace"; `CONTINUATION_PACKAGE.md:1062`: "every traced id covered with no gap" | 44 URS ids vs **74** traced ids → **30 orphans**. The pack crosses only URS → matrix; CI prints the gaps and never fails; no test enforces the correspondence. (The reverse claim *is* true) |
| **D-03** | **High** | `CONTINUATION_PACKAGE.md:999-1004`: S1, S2, S4, S5 are "**Done — PK-Sim**", under its own rule at `:1030` that a stage is Done only when a campaign has passed it on real PK-Sim | True for a **known-truth synthetic** campaign (Trace D). On a real client-style project the pipeline stops at S2 (Trace B), **T-30 is still `todo`**, and the same table's "What is missing" column says "clinical-data proof" |
| **D-04** | **High** | `ARCHITECTURE_BOUNDARIES.md:50` and `boundaries.toml:51-54`: the response ratchet guards "every router" since phase 9; `CONTINUATION_PACKAGE.md:1046`: "every API answer typed" | `[response] routers` lists 14; there are 19. `admin_api` (29 routes), `dataroom_api` (25), `slots_api`, `members_api`, `archive_api` are outside it. **The code claim is true** — all 62 are typed — **the guard claim is false** |
| **D-05** | **High** | `CONTINUATION_PACKAGE.md:5`: "Last brought up to date: 2026-11-27", named by `CLAUDE.md` as the entry point | HEAD is 2026-12-15. §4 omits the reading rebuild (T73–T95), the **merged and deployed** three-screen rebuild (T92), the fitting strategist (FS-00…FS-28) and T66's reality check. The document warns about exactly this itself |
| **D-06** | **High** | `docs/SME_SIGNOFF.md:30`: "525 markers in 102 files", with Appendix A mapping "every one of them" | Re-running its own sweep at this commit: **590 markers in 132 files**. Version column stale in ≥ 3 places (MS-01 1.3 vs 1.4.1; acceptance 2026.2-draft vs 2026.3-draft; slot catalogue 0.2 vs 0.5). The 17 reading checklists have **no register item** |
| **D-07** | **High** | `CLAUDE.md`: SME-governed content is protected by the locked-file manifest | **Seven** rulesets in `modeler_project` declare the same governance in their headers and are **not locked**; an eighth has no `status:` line at all (B10) |
| **D-08** | **High** | `ARCHITECTURE_PACK.md:546-558`: an `EngineAdapter` Protocol with seven methods and two attributes | No such protocol. The real port is one callable plus a factory. "A third party implementing the documented contract would build an incompatible engine" |
| **D-09** | Medium | `ARCHITECTURE_PACK.md:565-572`: the `job.json` example — relative paths, `options:{export, run_for_all_outputs, seed}`, a `limits:{timeout_s}` block | Absolute paths, extensioned names, a different option vocabulary, and **no `limits` block at all** — the timeout is host-side only and the engine never learns it |
| **D-10** | Medium | `ARCHITECTURE_PACK.md` ~`:590` and `ENGINEERING_PLAN.md` §9.3: the image is built with `renv::restore()` from a recorded `renv.lock`, including `tlf` | **No `renv.lock` exists**; the Dockerfile uses `install.packages` plus pinned commits and **deletes** renv from the ospsuite source tree; `tlf` is not installed. (The shipped pinning is *stronger*; the document is simply wrong) |
| **D-11** | Medium | `ENGINEERING_PLAN.md:130, 519`: fit planning uses `engine_benchmarks.seconds_per_simulation`, with a ">20 % regression fails" gate | No such table (the identifier occurs once, in that line), no committed `benchmark.json`, no gate. The value is the literal `0.506` |
| **D-12** | Medium | `ARCHITECTURE_PACK.md` §5.8 (F-405): an `engine_images` row with qualified contexts of use, a QA e-signature and status `QUALIFIED` | `registration.py:70-72` always emits `BUILT` with empty contexts; CI writes a file artifact; the table lacks the columns (B5) |
| **D-13** | Medium | `ARCHITECTURE_PACK.md` §5.8: Part 11 controls — Object Lock WORM, `sign:review`/`sign:approve`/`sign:qa_release` scopes, mTLS/SPIFFE, a training-record gate | **Zero hits** for SPIFFE, mTLS, the three scopes and any LMS. Object Lock is a comment only. **Four of fifteen control rows DOCUMENTED ONLY** |
| **D-14** | Medium | `ARCHITECTURE_PACK.md` §2.2/§4.1 and §1: APP-17 PK/PD, F-306 and F-308 via MoBi; MoBi treated as an available engine component | **No MoBi anywhere in code.** Q8 is unanswered; MS-01 puts `pd.*` out of scope. The claim "all PBPK applications" is unsupported for APP-09, APP-15, APP-16, APP-17, APP-18 and APP-19 (§6.6, §17) |
| **D-15** | Medium | `CONTINUATION_PACKAGE.md:1062`: "T-23, T-24, T-32 — Done as libraries, **not wired into campaigns**" | `package_activities.py:340-351, 411-419` calls `assemble_bundle` + `verify_reproduction` **inside** the campaign and gates the zip on the result. **Documentation behind code** |
| **D-16** | Medium | MS-01 §10 "Mapping to code" (`PBPK_MODELING_WORKFLOW.md:492-504`, **locked**) marks `cpf`, `campaign.split`, `diagnostics` + `diag_rules.yaml`, `modeler_agents.strategist` and the population/sensitivity tasks as "**(to build)**" | All exist and most are locked files. **MS-01 is embedded verbatim in every MAP**, so a regulator reading a MAP sees "(to build)" against components the campaign ran |
| **D-17** | Medium | `CLAUDE.md`: a password never appears in a request | Honoured everywhere **except** the two Temporal escalation routes (B11) and the `sign_record` helper that exists only for them |
| **D-18** | Medium | `strategist.py:9-10`: "every proposal and rejection is handed to `log_step` for the append-only ledger" | `choose_action` passes **no `log_step`** — nothing from the strategist is ever logged (§13.6) |
| **D-19** | Medium | `pksim_paths.py:7-8` states a MUST: "the fit-spec builder MUST verify each resolved path exists in the actual simulation before fitting" | `build_fit_spec` performs no such check; `run_pi.R:311` calls `getParameter` unguarded, so a wrong path fails inside the engine |
| **D-20** | Medium | `cpf/binding.py:1-8`: "before anything is built, every parameter that names a compound process is checked against the catalog … a parameter the engine cannot place raises `BindingError`" | `bind()` has **no production caller**; `build_from_cpf` never takes a `Catalog`. The *other* guards (§6.4) do the work |
| **D-21** | Low | Five further local contradictions, each harmless alone but misleading in place | `diag_rules.yaml` declares `routes:` on every rule and `diagnostics.py` never reads it (route logic is hard-coded); `campaign/evaluate.py:10-11` calls the predicted AUC "trapezoidal … matching the engine's `AUC_tEnd`" while the call uses linear-up/log-down; `cpf/formulations.py:24-25` says particle dissolution is not placed yet (it is, and is tested); `round_build.py:3` calls `build_round_snapshot` "a thin adapter" (it is 110+ lines including the whole fit-request assembly); `pbpk_acceptance_criteria.yaml:68` says eight `evidence_requirements` are "checked by the report generator" and **nothing reads that key** |

**Also recorded, as internal inconsistencies rather than doc-vs-code:** the continuation package states MS-01 v1.3
where MS-01 and the code say v1.4.1; "758 Python tests" where there are 3 510 test functions (5 217 cases); "19 Playwright flows" **and** "32
browser flows" in the same table cell where there are 91 specs; "35 boundary exceptions remain" and "4 exceptions
remain" in the same cell as "no boundary exception left" (there are **zero**); `ARCHITECTURE_BOUNDARIES.md` headed
"phases 1–3 in force" while its own §6 marks phases 1–9 done; the locked-file table saying four rulesets where there
are five, and omitting two locked patterns; 15 tracker rows with no task brief, clustered on the largest and most
recent work; `ARCHITECTURE_PACK.md` §5.9's frontend stack (Zustand, AG Grid, Ketcher, Next 15) matching none of the
app's dependencies; its §0 A6 delivery team of ~13 people against a single owner; and `P5_PLAN_CANVAS.md` describing
a page structure T92 superseded, with no superseded banner.

---

## 26. Reusable architectural foundations

What a next-generation MAP/RUN layer should keep, in order of value.

### 26.1 Keep unchanged

| Foundation | Why it is worth keeping | Where |
|---|---|---|
| **The CPF as the single system of record, with every simulation regenerated from it** | A fitted value propagates to every dependent simulation **by construction**; nothing can go stale; cross-study inconsistency is impossible. This one decision answers four of the nine governance questions in §15.1 | `cpf/`, `build_round_snapshot` |
| **Harvest, never invent** | PK-Sim names, units, paths, process tables, kidney parameters, meal templates and expression profiles all carry a dated harvest provenance, and the code raises rather than guesses — five distinct exception types exist for this purpose. A 104-id characterization snapshot pins the vocabulary | `pksim_paths.py`, `catalog.py`, `reference/osp_import.py`, `parameter-vocabulary.json` |
| **The engine as a hash-verified subprocess behind an entry-point port** | One callable, one JSON file, an allow-listed environment, sha256 both ways, process-group cancellation, and a manifest carrying the engine's own `sessionInfo()`. A second engine is plumbing, not surgery | `ports.py`, `runner.py` |
| **Triple-pinned engine provenance** | Release commit **and** tarball sha256 **and** a per-file source-tree hash, with a post-install assertion that fails the build on any drift — and upstream newer versions actively refused | `Dockerfile:39-77` |
| **The PI layer** | Multi-study simultaneous fitting, log scales, relative groups with factor-bound narrowing, Hessian CIs re-keyed to CPF ids, a missing CI interpreted as evidence of non-identifiability, and a known-truth golden test that recovers a planted factor to 3 % | `fit_spec.py`, `run_pi.R`, `pi_relative_group.R` |
| **Acceptance frozen at signing (D-35)** | The campaign is judged by the criteria that were signed, not the current ruleset file. This is the post-hoc-criteria control, implemented in four lines | `MapAcceptance.as_ruleset()` |
| **The CPF-vs-MAP guard (D-36)** | A run whose CPF departs from its signed plan is refused outside development, and the departures are named | `cpf_differences`, `run_guard` |
| **Write-once artifacts with computed, recursive staleness and explicit lineage** | Staleness "cannot drift from the facts"; approvals bind a content hash; impact is previewed without saving | `workspace.py`, `store.py` |
| **Two hash-chained audit trails, with the mirror called first** | A Part 11 database refusal **kills** the file append, so no event exists only in the file. `verify()` returns the index of the first broken link | `audit.py`, `intake_store.py` |
| **The reproducibility gate** | A fresh-engine re-run compared **cell by cell at 1e-6** for numeric tables and byte-exactly otherwise; a real `rerun_all.R`; the zip withheld unless it passes | `reproducibility.py`, `package_activities.py` |
| **The real-data rule (D-19)** | A verdict on synthetic or illustrative data is "TEST ONLY" and cannot be signed; an *unrecorded* origin is not real either | `data_origin.py` |
| **Engine identity on every record** | A fixture is `software-fixture:<name>`, never PK-Sim; PQ-01 depends on it. "No record of a fixture run names PK-Sim" | `runtime.py:60-85` |
| **The report that refuses unsourced numbers** | Every figure in prose must resolve to an evidence token; `render_markdown(strict=True)` refuses otherwise | `report/mar.py` |
| **Agents propose, code validates, people decide** | Enforced by a layer boundary, a validating submit-tool loop, digit redaction, verbatim quote checks and a complete run ledger | §13 |
| **Eight enforced layers with zero exceptions, and a pinned API contract** | 14 architecture tests; the exception list can only shrink; the OpenAPI snapshot is byte-compared and the web types are generated from it | `tests/architecture/` |
| **Locked files with a deliberate refresh** | 80 files, 35 patterns, re-verified clean in this inspection | `locked-files.json` |
| **Honesty as a first-class output** | `split_limitations`, `skip_reason`, "NOT PLACED IN THE MODEL", "FIT NOT RUN in round N (action): why", "not achievable", `NOT_RUN` with a reason, `unreadable` rather than absent, and disagreeing readings that block a fact. A next-generation layer should preserve this habit above all | throughout |

### 26.2 Extend rather than replace

| Foundation | The extension |
|---|---|
| `MapDocument` | add an **activity plan** beside `stage_plan`; keep `content_sha256`'s unset-field discipline so existing signatures stay valid |
| `plan_stage` → `StagePlan{kind, studies, skip_reason, notes}` | already the right shape for a node in a graph — give it prerequisites and a dependency set |
| `RoundContext` | replace the stage-shaped fields (`stage`, `round_index`, `phase`) with a node identity and a dependency set |
| The diagnostics ruleset | keep the closed-action-set guarantee and the "escalate rather than invent" rule; add mechanism-level evidence (FS-11/FS-12) and **populate the five dead evidence fields** (B1) |
| The strategist seam | wire `llm_decider`, pass `log_step`, and keep `action_id` as the hard constraint with parameters and bounds advisory |
| `_run_jobs` / `fit_workers` | proven engine-level parallelism (75.9× on 47 cores) — lift it from "inside a round" to "across activities" |
| The analysis-template mechanism | schema, loader, `never_default` discipline, MAP pinning by version, review panel and an S6 step all exist for one template; add the steps the others name |
| `_persist` + the resume blob | per-stage checkpointing exists; add within-activity checkpoints and a rewind operation |

### 26.3 The three decisions a new layer must make first

1. **Is a scientific activity a value or a stage?** Everything in §18 and §21 turns on this. The repository's own
   answer-in-progress is FS-18, "the fitting plan model and its code generator".
2. **Where does the MS-01 strategy live once it is no longer a module constant?** It is currently a locked constant
   *and* embedded verbatim in every MAP *and* the thing a regulator reads. MS-01 v2 (FS-24) is the owner's planned
   answer, with a migration rule already decided: "MAPs signed under MS-01 v1.4 keep the old loop until re-signed".
3. **Is MoBi in or out?** Open question Q8 — "MoBi module coupling vs R-side PD (rxode2) — which will customers accept
   in submissions?" — gates PK/PD, biologics TMDD, lactation, and arguably the non-oral routes. Nothing can be
   designed for APP-16/APP-17 until it is answered.

---

## 27. Unresolved product and scientific questions

Only questions the repository **cannot** answer. For each: why the code cannot settle it, which decision depends on
it, whether it blocks, and what evidence would resolve it.

| # | Question | Why the codebase cannot answer it | Decision it gates | Blocking? | What would resolve it |
|---|---|---|---|---|---|
| **Q1** | **Will an SME sign the acceptance criteria, diagnostic thresholds, evidence-signal thresholds, f2 conditions, DDI cut-offs, fit bounds and slot tolerances — and with what changes?** | Every ruleset is owner-approved and `status: UNVERIFIED`; the repository records *that* sign-off is pending, never its outcome. The \|PE\| < 10 % rule is explicitly "the owner's project standard, stricter than any FDA/EMA default" | Whether any numeric limit in the product is final; whether a tightened criterion makes the loop escalate more often than it passes (Trace B escalated at exactly +10.0 %) | **YES** — for a regulatory claim, not for building | A signed SME review of `docs/SME_SIGNOFF.md`'s 590 markers |
| **Q2** | **Is MoBi in scope, or is PK/PD to be an R-side model?** (the pack's own open question **Q8**, still unanswered) | No MoBi code exists and the two requirement drafts that mention it say "which engine or MoBi model holds them is the engine decision" | APP-16 biologics, APP-17 PK/PD, lactation, and the non-buildable routes; whether a model *structure* must become a controlled, versioned, hashed artifact beside the CPF | **YES** for those applications | A product decision, informed by what reviewers accept in submissions |
| **Q3** | **Should a person be able to add a fit parameter, change a bound, or redirect a stage during a run?** | The product currently says no — the escalation offers retry / accept-best / abort, and "none adds a fit parameter". Whether that is the intended ceiling or an unfinished feature is a judgement about regulatory defensibility that the code cannot make | Whether the calibration loop stays closed-set, or becomes a supervised loop with signed mid-run interventions. Trace B is the concrete case: the fit worked, the model was still wrong, and the parameter that would have helped was legal but untried | **YES** — it determines the whole shape of a next-generation RUN | The owner's ruling, plus an SME view on whether a signed mid-run parameter addition is defensible under ICH M15 §4.2 |
| **Q4** | **Is the "learn" path (MS-01 §6.6) retained?** | It moves a failed external-validation study into fitting; it is capped, guardrailed and signed, but the fitting-strategist work has already flagged that it conflicts with the owner's own rule | Whether validation-data leakage is prevented absolutely or by a controlled exception | **YES** for the validation design | An SME ruling; FS-24 already proposes retiring or reworking it |
| **Q5** | **What does "qualified" mean for this platform, and for which contexts of use?** | `registration.py` always emits `BUILT`; nothing sets `QUALIFIED`; the `engine_images` table cannot hold the record; F-405 steps 4–6 do not exist | Whether a submission can claim a qualified computational platform; what a per-CoU qualification record must contain | **YES** for a submission | A QA/CSV process definition, then a schema and the steps |
| **Q6** | **Which regulatory jurisdictions, and does any of them need its own criteria, report template or evidence set?** | One acceptance ruleset, one template set, and `agencies` is free text. `ARCHITECTURE_PACK.md` A1 anticipates "a region-specific report template set" if the assumption fails | Whether jurisdiction becomes a real dimension (§16, dimension 40) | Non-blocking now | Regulatory intelligence per target agency |
| **Q7** | **Is Temporal finished or deleted?** | Fully built, a strict subset (SJ, S6, S7 hard-SKIP), not deployed, and `MODELER_EXECUTION_BACKEND` defaults to `local` everywhere. The repository shows both a complete implementation and a deliberate decision not to use it | Whether a distributed activity graph is the target runtime, or the single-node runner is; whether the presigned credential-free engine plane (D11) is ever wired | **YES** for orchestration design | The owner's deployment intent |
| **Q8** | **What is the real per-simulation cost on the target hardware today?** | `0.506 s` was measured once, 2026-09-15, on one machine, and is carried as a Python literal; no `benchmark.json` is committed and no regression gate exists. The one-hour goal is sized on it | Whether the one-hour goal holds; how many multistart starts fit a stage's budget; whether parallel activities are needed to meet it | Non-blocking, but it **silently invalidates every budget** if wrong | Run `benchmark.R` on the current server and image, and commit the result |
| **Q9** | **Does the S7 package actually satisfy a reviewer?** | The package has never been produced from a real campaign; the MAR is unsigned; M15 influence/consequence is not captured; `.pksim5` has not been generated in a campaign; PDF/A-2b conformance on the server is untested | What the submission deliverable must contain | **YES** for a submission | One complete campaign to S7 on real PK-Sim, then a reviewer's or QA's read of the package |
| **Q10** | **Should the slot agents run in a live Data room?** | They exist, are tested, and have no caller; the API exposes only read, choose and verify. Whether that is an unfinished wiring or a deliberate hold is not recorded | Whether the room fills PK-Sim inputs automatically or a person fills every one | Non-blocking (a person can fill them) | The owner's ruling; finding T19-M1 names it as blocking T4's proof |
| **Q11** | **What is the authoritative decision register?** | Three overlapping schemes exist — `D1`–`D16` in the continuation package, `D-01`–`D-37` in the start-up pipeline plan, and ~40 un-numbered prose decisions in the tracker. **`D1` and `D-01` are different schemes with colliding numbers**, and there is no `D-38+` | Whether a new design can cite a decision unambiguously | Non-blocking, but a real hazard | One allocator and one file |
| **Q12** | **Is a client's observed data ever patient-level, and under which jurisdiction?** | `ARCHITECTURE_PACK.md` A3 assumes aggregated or pseudonymised data with no direct identifiers; the code reads individual-level CDISC subject data and has a personal-data detector, so the assumption is enforced by *detection*, not by architecture | Whether a GDPR/HIPAA de-identification layer and a DPIA per tenant are needed (A3's own stated consequence) | Non-blocking now | A data-protection assessment per deployment |

### 27.1 Questions deliberately excluded

These are discoverable in the repository and are **not** asked: what MAP and RUN mean; which applications are
supported; which rulesets exist and at what version; what the engine is and how it is pinned; what the acceptance
tiers are; how signatures, audit and reproducibility work; whether MoBi is integrated; what has been run on real
PK-Sim; which layer may import which; and what the API surface is. Every one is answered above with a citation.

---

## 28. Source-code evidence appendix

Paths are repository-relative at commit `6df04ff5`. Line numbers are given where a claim rests on a specific
construct; where a whole module is the evidence, the symbol is named instead.

### 28.1 MAP and RUN

| Claim | Evidence |
|---|---|
| MAP = Modeling Analysis Plan, generated deterministically | `packages/pbpk-domain/src/pbpk_domain/campaign/map.py:1-10` (docstring), `generate_map` ≈`:635-712` |
| The stage plan is a module constant, not per project | `campaign/map.py:45-82` `STAGE_PLAN`; `:85-88` `BUDGET_FRACTION`; `:52` `MS01_VERSION` |
| The eight escalation triggers signed into every MAP | `campaign/map.py:90-99` `ESCALATION_TRIGGERS` |
| Signing binds a content hash and refuses an incomplete application | `campaign/map.py` `content_sha256`, `sign`, `revise`, `invalidates_prior_campaigns` |
| Acceptance frozen at signing (D-35) | `campaign/map.py` `MapAcceptance.as_ruleset()` |
| The CPF-vs-MAP guard (D-36) | `campaign/map.py` `cpf_differences`; `services/orchestrator/src/modeler_orchestrator/campaign_activities.py:135-145` `_map_departures` |
| Stage coverage, kinds and documented skip reasons | `campaign/map.py` `stage_coverage`, `_SKIP_REASON` ≈`:115-128` |
| The MAP artifact has exactly one writer | `packages/project-model/src/modeler_project/map_artifact.py`; `tests/architecture/boundaries.toml` `[owners] map` |
| The stage sequence is a plain `for` over a fixed tuple | `packages/run-contracts/src/modeler_contracts/runs.py` `CAMPAIGN_STAGES`; `services/orchestrator/src/modeler_orchestrator/local_runner.py:479` |
| Five-way stage-kind dispatch | `local_runner.py:519-529`; `campaign_activities.py:167-195` `plan_stage` |
| The bounded round loop and its three exits | `local_runner.py:620-683` `_run_stage` |
| The round's activity chain, written longhand | `local_runner.py:1002-1055` `_run_round` |
| The human signature gate before S6 | `local_runner.py:480-495` `_GATED_STAGE` |
| Escalation resolution and the S5 feedback cycle | `local_runner.py:1317-1416` `resolve_escalation`; `:1417-1459` `_start_cycle`; `feedback.py` |
| The no-regression gate | `local_runner.py:537-556`; `:840-864` `_no_regression` |
| Temporal hard-SKIPs SJ, S6 and S7 | `services/orchestrator/src/modeler_orchestrator/campaign.py:356-364` |
| The four run-integrity gates | `services/api/src/modeler_api/run_guard.py:80-177`; applied `campaign_api.py:50-53` |

### 28.2 The calibration decision

| Claim | Evidence |
|---|---|
| Diagnosis maps evidence → cause → ordered permitted actions | `campaign_activities.py:1022-1138` `diagnose_round`; `packages/pbpk-domain/src/pbpk_domain/diagnostics.py` `compute_evidence`, `diagnose` |
| The ruleset is a closed set the strategist may not extend | `packages/pbpk-domain/src/pbpk_domain/rulesets/diag_rules.yaml:1-13` (header), `:11-13` (`id`, `version "0.7"`, `status UNVERIFIED`), `:56-62` (thresholds), `:64-262` (20 rules) |
| The production call passes no decider and no log_step | `campaign_activities.py:1139-1159` `choose_action`, with the explanatory comment at `:1143-1148` |
| `decide` short-circuits to the first untried permitted action | `services/agents/src/modeler_agents/strategist.py:104-143`; `available_actions` `:71-74` |
| `llm_decider` has no production caller | `strategist.py:171-189`; grep: only `services/agents/tests/test_strategist.py` |
| Five diagnostic rules can never fire | `campaign_activities.py:1072-1117` (the fields never set) vs `diag_rules.yaml` rules `permeability_limited`, `enterohepatic_recycling`, `time_dependent_clearance`, `fed_solubility`, `gastric_emptying` |
| The three candidate filters | `campaign/map.py:45-82`; `diagnostics.py` `_action_valid`; `campaign_activities.py:886-920` `_fittable_candidates` |

### 28.3 Fitting

| Claim | Evidence |
|---|---|
| The fit request is assembled from the action, the CPF and the MAP | `campaign_activities.py:297-409` `_build_fit_request`; `:225-254` `_stage_fits`; `:222` `FIT_OPS`; `:439` `needs_fit` |
| The PI spec builder refuses rather than guesses | `packages/pbpk-domain/src/pbpk_domain/fit_spec.py:217-284` `build_fit_spec`; `:166-177` `_bounds`; `:130-158` `_fit_groups`; `:202-214` `study_weights` |
| Estimates are committed as a new CPF version with uncertainty | `campaign_activities.py:686-740` `_apply_round_fit`; `fit_spec.py:287-313` `apply_fit_estimates` |
| Multistart planning and assessment | `packages/pbpk-domain/src/pbpk_domain/fitting.py:48-54`, `:116-140`, `:193-242`; `services/orchestrator/src/modeler_orchestrator/fitting_activities.py:28-52` |
| Parallel starts | `local_runner.py:1071-1079` `_run_fit`; `:1081-1091` `_run_jobs`; `:148-158` `fit_workers` |
| The optimiser layer, algorithms, log scale and relative groups | `services/engine-worker/r/run_pi.R:67-87`, `:120-204`, `:241-290`, `:370-423` |
| The base-unit trap, with its date | `run_pi.R:301-306` |
| Hessian-only CIs, and a missing CI read as non-identifiability | `run_pi.R:268-270`, `:210-233`, `:420-422` |
| Known-truth group/log-scale verification | `services/engine-worker/golden/pi_relative_group.R` |

### 28.4 Engine integration

| Claim | Evidence |
|---|---|
| Subprocess contract, env allow-list, double hash verification | `services/engine-worker/src/modeler_engine/runner.py:28`, `:101-143`, `:111-117`, `:170-180`; `r/run_job.R:35-44` |
| Eight tasks; an unknown task stops | `modeler_contracts/runs.py:13-16`; `run_job.R:172-372`, `:372` |
| The manifest's contents | `modeler_contracts/runs.py:46-57`; `runner.py:154-168`; `run_job.R:46-57` |
| Exit codes, timeouts, cancellation | `runner.py:51-63`, `:130-143`, `:206-229` |
| The engine is reached through an entry point, never imported | `services/engine-worker/pyproject.toml:15-16`; `modeler_contracts/ports.py:51-58`; `runner.py:5` (the GPLv2 reason) |
| Version pinning and the build-failing assertion | `services/engine-worker/Dockerfile:39-77` |
| `.pksim5` produced by PK-Sim itself | `run_job.R:202-206`; `package_activities.py:309-330` |
| The structural round trip with a content comparison | `services/engine-worker/golden/golden_roundtrip.R:53-77` |
| The numeric round trip at 1e-6 of peak | `services/engine-worker/golden/reference_compare.R`; `.github/workflows/reference-models.yml:40-73` |
| The golden gate blocks image publication | `services/engine-worker/src/modeler_engine/registration.py:19`, `:43-48`; `.github/workflows/engine-image.yml` |
| Qualification stops at `BUILT` | `registration.py:70-72`; `services/api/migrations/0001_core.sql:23-31` |
| macOS segfaults, verified | `golden/golden_roundtrip.R:46-50`, `:80-82`; `r/harvest_catalog.R:202-216`; `run_job.R:6` |
| The benchmark, and the literal that replaces it | `r/benchmark.R`; `campaign_activities.py:68` |
| Fixture labelling and the one gap | `modeler_contracts/runtime.py:60-85`, `:126-138`; `deploy/dev/stub_engine.py`; `deploy/dev/analytical_engine.py:240-244` |

### 28.5 Science core

| Claim | Evidence |
|---|---|
| The CPF models and their invariants | `packages/pbpk-domain/src/pbpk_domain/cpf/models.py:20-262`, `:159-174`, `:64-88`, `:203-222` |
| The CPF → snapshot build | `cpf/build.py:618` `build_from_cpf`; `:675` `build_from_system`; `:494` `_compound_from_cpf`; `snapshot/builder.py` |
| The unbound-process guard, five layers | `cpf/build.py:597-608`, `:151-157`, `:361`, `:364`; `campaign/round_build.py:326-331`; `parameters/registry.yaml:38-41,72`; `tests/test_parameter_registry.py:134-150` |
| The ValueOrigin guard, with its verification date | `snapshot/models.py:21-49`, `:69-78`; `cpf/build.py:367-379`; `tests/test_snapshot.py:26-35`; `tests/test_cpf.py:269-280` |
| The parameter registry and its characterization snapshot | `parameters/registry.yaml` (51 rules); `parameters/__init__.py:51-74`; `docs/architecture/parameter-vocabulary.json` (104 ids); `tests/architecture/test_parameter_characterization.py` |
| Harvested PK-Sim paths, with their provenance | `pksim_paths.py:1-26`, `:51-92`; `kidney.py:7-27` |
| Acceptance tiers, groups and the strict \|PE\| rule | `acceptance.py:39`, `:44-50`, `:119-145`, `:161`; `rulesets/pbpk_acceptance_criteria.yaml:15-17`, `:37-65` |
| Round evaluation at the observed sampling times | `campaign/evaluate.py:123-206`, `:72`, `:244-286`, `:218-241` |
| Study classification, information score and the split | `campaign/split.py:274-301`, `:304-316`, `:350-525` |
| Stage snapshot building, and raising rather than skipping in a fit stage | `campaign/round_build.py:349-410`, `:253-257`, `:365-368`, `:58` |
| Identifiability, before and after a fit | `campaign/identifiability.py:55-108`; `identifiability.py:56-92` |
| VPC, prediction and uncertainty | `campaign/vpc.py`; `campaign/prediction.py:30-31`, `:81-87` |
| The model system | `system.py:32-264` |
| M15, reproducibility and the report | `m15.py:30-38`, `:67-109`; `reproducibility.py:44-47`, `:107-147`, `:155-186`; `report/mar.py:23`, `:163-188`, `:203-231` |
| The real-data rule | `data_origin.py:27`, `:75-88` |
| The mechanism catalogue is empty | `mechanisms/catalog.py:140-160`, `:247`; verified at runtime: version 0.1, status UNVERIFIED, 0 mechanisms |
| The stale CPF JSON Schema | `packages/pbpk-domain/schemas/cpf.schema.json` — `$defs` lack `FitGroup`, `CPF` lacks `fit_groups`, `Provenance` lacks `evidence` |

### 28.6 Governance, API and web

| Claim | Evidence |
|---|---|
| Layers, seams, config readers | `tests/architecture/boundaries.toml`; `docs/ARCHITECTURE_BOUNDARIES.md:10-24` |
| The 14 architecture tests | `tests/architecture/` (`test_import_boundaries`, `test_openapi_contract`, `test_locked_files`, `test_parameter_vocabulary`, `test_parameter_characterization`, `test_parameter_registry`, `test_response_models`, `test_artifact_owners`, `test_config_reads`, `test_process_state`, `test_web_client`, `test_engine_identity`, `test_agent_model_seam`, plus `boundaries.toml`) |
| Locked files | `docs/architecture/locked-files.json` (35 patterns, 80 files); `tests/architecture/test_locked_files.py` |
| Write-once artifacts, computed staleness, approvals | `packages/project-model/src/modeler_project/store.py:58-83`, `:107-112`, `:140-160`; `workspace.py:134-145`, `:150-169`, `:173-203` |
| Both audit chains | `modeler_project/audit.py:20`, `:43-44`, `:82-108`, `:110-117`; `intake_store.py:90-92`, `:104-171` |
| Postgres Part 11 immutability | `services/api/migrations/0001_core.sql:118-165` |
| Signatures | `services/api/src/modeler_api/compliance/signatures.py:3-6`, `:53`, `:71`, `:88-115`; `signatures_api.py:87-132` |
| Authentication and the dev bypass | `services/api/src/modeler_api/auth.py:67-87`, `:90-103`, `:156-169`; `config.py:58-71` |
| The unsafe Temporal escalation routes | `services/api/src/modeler_api/escalations.py:99-118`, `:139-182` |
| The OpenAPI contract | `docs/api/openapi.json` (184 paths / 203 operations / 682 schemas); `tests/architecture/test_openapi_contract.py` |
| The web seams | `apps/web/lib/api.ts`; `lib/hooks.ts`; `lib/run-plan.ts:89-138`; `proxy.ts:34-50`; `tests/architecture/test_web_client.py` |
| Application support, verbatim | `packages/project-model/src/modeler_project/plan.py:286`, `:296-318` |
| MoBi's entire presence | `docs/ARCHITECTURE_PACK.md:19,74,81,82,114,157,199,201,749,952`; `packages/project-model/src/modeler_project/feasibility.py:37,186-187,224-226`; `requirement_drafts/dermal.yaml:14,171`; `ocular.yaml:15,144`; `dataroom/detectors.py:33`; `docs/PBPK_MODELING_WORKFLOW.md:123,439` |

### 28.7 Run evidence

| Claim | Evidence |
|---|---|
| Three recorded runs of validation project 1 | `validation/RUNS.md` |
| The 2026-12-09 server run, step by step | `validation/walkthroughs/2026-12-09-project-1-server.md` (241 lines) |
| The 2026-12-11 blocked walk | `validation/walkthroughs/2026-12-11-project-1-reality-check-rerun.md` (196 lines) |
| What the validation set found in the platform | `validation/FINDINGS.md` (F1–F4, G1–G3, R1–R11, Q1–Q2, S1–S2) |
| The never-run IV + oral trace | `validation/projects/03-midazolam-ddi/README.md` and `expected/EXPECTED_RESULTS.md` |
| The known-truth S0 → S5 recovery | `CHANGELOG.md:17291-17297` |
| Reference round-trip outcomes | `CHANGELOG.md:14213, 14505, 15935, 15945-15952, 16163, 16393, 16416` |
| Committed real PK-Sim outputs | `services/orchestrator/tests/fixtures/engine/read-parameters-2026-12-08/`, `.../kidney-parameters-2026-12-08/` (each with `SOURCES.md`); `services/engine-worker/golden/results_sample/` |
| Fixture-engine case studies, declared as such | `reports/case-studies/summary.json` — `"engine": "analytical stand-in (NOT PK-Sim)"`. **Not in the repository:** `reports/` is gitignored (`.gitignore:23`), so this file exists only on the machine that produced it and a reader cannot open it. The claim it supports — that a fixture run is recorded as a fixture — is verifiable instead from `modeler_contracts/runtime.py:60-85`, which is committed |
| The journey has never been completed by a user | `docs/plans/TRACKER.md`, "Current focus" |

---

## 29. Glossary

| Term | Meaning in this product |
|---|---|
| **APP-nn** | One of 19 declared modelling applications (APP-01 model build … APP-19 chemical risk). `APPLICATION_SUPPORT` states what the campaign does with each |
| **Branch** | A discrete method choice a stage **compares** rather than fits — in practice PK-Sim's partition-coefficient and permeability calculation methods at S1 |
| **Campaign** | One execution of the S0–S7 pipeline against a signed MAP. The product's word for a RUN |
| **CPF — Compound Parameter Framework** | The immutable, versioned parameter document for one compound. **The system of record**: every simulation is regenerated from it |
| **Context of use** | ICH M15's statement of what the model is relied on for; prose in the MAP and the M15 table |
| **D-nn / Dn** | A recorded owner decision. **Two colliding schemes exist** (`D1`–`D16` and `D-01`–`D-37`) — see Q11 |
| **Data room** | Screen 1: where a client delivery is read, described, checked and decided, ending in the signed **Send to the model** |
| **Engine manifest** | What an engine job returns: status, engine id, image digest, input hashes, output files with hashes, warnings, the engine's own `sessionInfo()`, and a 4 KB stderr tail |
| **Escalation** | A stage stopping for a person. Ten reasons; every resolution (retry / accept_best / abort) is signed |
| **Evidence grade (A–D)** | How good one source is for one value. A primary, complete, quoted report is A; an assumption is D. "A prediction never outgrades a measurement" |
| **Fit group** | Parameters fitted as one through a dimensionless factor (PK-Sim's "Use as Factor"), preserving their split. Requires a `reason` and a `split_source`, and is signed with the MAP |
| **FS-nn** | A row of the fitting-strategist workstream (FS-00…FS-28), the owner's own rebuild of the calibration decision layer |
| **Gate** | A pass/fail check that ends a loop: the acceptance gate, the VPC gate, the S0 readiness gate, the reproduction gate |
| **Gated (scenario)** | Whether a measurement **enters the acceptance gate and the fit** at a given stage, or is only *reported beside* it (a metabolite at a parent stage) |
| **GMFE** | Geometric mean fold error, `10^mean(|log10(pred/obs)|)` — the product's fold-error summary. (AFE and AAFE do not exist in this repository) |
| **ICH M15** | The MIDD guideline (Step 4, 29 Jan 2026) the product targets; the source of the model-risk tiering |
| **Internal / External / Supportive** | A study's split assignment: fitted / held out for validation / context only. Frozen in the MAP before any fitting |
| **MAP — Modeling Analysis Plan** | The signed, versioned, content-hashed plan a campaign runs against. **Not to be confused with "mapping"** |
| **mapping / MappingSpec** | How a spreadsheet or document table is read into values — a *data-ingestion* concept, unrelated to the MAP. A third sense, the **delivery map**, is per-file context |
| **MAR — Modeling Analysis Report** | The S7 report, in Markdown, DOCX and PDF/A-2b, in which every number in prose must resolve to an evidence token. **Not signed today** |
| **MIDD lead** | The role that signs the MAP; implemented as the `modeler-reviewer` realm role |
| **Model risk** | ICH M15 §2.1.5: derived from model influence and the consequence of a wrong decision; **it selects the acceptance tier** |
| **Model system** | Several compounds simulated together (parent, metabolites, enantiomers), each with its own CPF, judged per analyte |
| **MoBi** | The OSP suite's open-structure modelling tool. **Documented as the planned route for PK/PD and TMDD (P2); not integrated** |
| **MS-01** | `docs/PBPK_MODELING_WORKFLOW.md`, the operating procedure the platform executes. Currently v1.4.1, every increment UNVERIFIED |
| **PK-Sim** | The OSP suite's PBPK simulator, driven through the `ospsuite` R package. Version 12.3.173 via ospsuite 12.4.4 |
| **Plausibility** | A per-parameter range that fitting may **never** exceed; fit-policy bounds must lie inside it |
| **Round** | One pass through a stage's loop: build → simulate → (fit → re-simulate) → evaluate → diagnose → choose |
| **RUN** | Screen 3, and the campaign it starts. A fixed stage sequence with a bounded round loop and human signature gates |
| **Scenario** | One study's simulation plan in the MAP — 34 fields that `build_round_snapshot` turns into a simulation |
| **Slot** | One PK-Sim input, with its sources, tolerance and if-silent rule. A slot's state is matched / assumed / empty / to_be_fitted / PK-Sim default |
| **Snapshot** | A PK-Sim **project snapshot** in JSON (`Version 80`) — the executable model definition, regenerated from the CPF |
| **S0 … S7, SJ, SM** | The MS-01 stages: S0 readiness · S1 IV disposition · S2 oral absorption · S3 formulation and fed · **SM** metabolites · **SJ** joint refinement · S4 internal validation · S5 external validation · S6 prediction and applications · S7 report and package |
| **Step-up** | A fresh re-authentication (`acr=loa2`, `auth_time ≤ 300 s`) required before any electronic signature |
| **Strategist** | The agent that chooses among the diagnostics ruleset's permitted actions. **Deterministic in production** |
| **T-nn / Tnn** | A task row in `docs/plans/TRACKER.md` |
| **TEST ONLY** | The verdict label when a judgement rests on non-real observed data; it cannot be signed outside an exploratory project |
| **UNVERIFIED** | Owner-approved scientific content awaiting PBPK SME sign-off. **Every ruleset, the parameter registry, the slot catalogue and MS-01 carry it** |
| **VPC** | Visual predictive check: 100 virtual individuals; the gate needs ≥ 80 % of observed points inside the 5–95 % band. Gates S1 and S2; reported at S4 |

---

## Inspection coverage register

**Commit inspected:** `6df04ff5e04474ea1049c39af50a9eaa6b8347a3` (branch `main`, clean working tree, 2026-12-15).
**Method:** source reading only. One test suite was executed (`packages/pbpk-domain`: 874 passed, 1 skipped) and three
read-only verifications were performed (the OpenAPI snapshot rebuilt and compared; all 80 locked-file hashes
re-computed; the CPF JSON Schema regenerated and diffed). **No engine was run, no simulation executed, no workload
started, nothing deployed.**

**Revised 2026-12-17** (commit `5587fb14`+, the document's second pass). The first pass characterised
`packages/project-model`, `services/api`, `packages/data-intake`, `packages/storage` and `apps/web` from their module
docstrings and sizes; the second pass read them, and added §4.5–§4.6, §9.8–§9.10, §10.6–§10.7, §19.4–§19.5, §22.4,
§23.2 and §23.8–§23.9, plus the finding that three of the five campaign action verbs are never executed (B14). Counts
corrected against the code in the same pass: test functions 3 506 → **3 510**, locked files 79 → **80**,
`MapScenario` fields 28 → **34**, `ArtifactKind` members 16 → **15**, and MAP expanded as **Modeling** Analysis Plan,
which is what `campaign/map.py:1` calls it.

**Two findings that post-date the inspected commit**, recorded because they change what a reader should believe:

1. **The single-factor-signature deviation (§15.5a, R1, D-01) was checked on the server on 2026-12-16, read-only, and
   is not live.** The `modeler loa2 signing` flow requires the code of **everyone** (the admin-only sub-flow is
   DISABLED), and all 12 Part 11 signatures in the database are `oidc:loa2` by one signer whose TOTP credential was
   created in the same minute as the first signature — which is only possible if the code was already required of
   non-admins then. **No mis-recorded signature exists.** What remains is the *mechanism* (`keycloak.sh authenticator
   off` can be run again, and the record still cannot distinguish one factor from two) and a second gap found in the
   same check: **Keycloak admin event storage is off (`admin_event_entity` has 0 rows), so a change to the
   authentication flow that governs signing leaves no record at all.** §15.5a's reasoning stands; its "live" is now
   "reversible, and reverted".
2. **`make test` at `6df04ff5` on macOS prints 5 217 passed, 12 failed, 69 skipped in 5 min 46 s.** The 12 failures
   are a local-environment baseline, not regressions: each is a `FileNotFoundError` on a file the test's temporary
   repo does not copy, and they fail identically on a clean checkout. CI is the authority for a green run.

### Examined in full

| Area | What was read |
|---|---|
| `packages/pbpk-domain/src/pbpk_domain/` | every module; `cpf/`, `campaign/`, `snapshot/`, `reference/`, `report/`, `parameters/`, `slots/`, `mechanisms/`, all five `rulesets/*.yaml`, both `analysis_templates/*.yaml`, the six `requirements/*.yaml`, `schemas/cpf.schema.json` |
| `packages/run-contracts/` | all of it (`runs.py`, `ports.py`, `runtime.py`) |
| `services/orchestrator/src/modeler_orchestrator/` | every module; `local_runner.py` (1 507 lines) and `campaign_activities.py` (1 191 lines) read in full |
| `services/engine-worker/` | `src/modeler_engine/` in full; `r/run_job.R`, `r/run_pi.R`, `r/harvest_catalog.R`, `r/benchmark.R`; the `Dockerfile`; the `golden/` scripts and `catalog.json` |
| `services/agents/src/modeler_agents/` | `strategist.py` and `llm.py` in full; all 22 agents enumerated with their prompts, schemas and validation; `claude.py`, `spend.py`, `run_store.py`, `web_search.py`, `structured_sources.py`, `public_cache.py`, `sources.py`, `dataroom/`, `slots/` |
| `deploy/dev/` | `stub_engine.py`, `analytical_engine.py`, `docker_engine.sh`, `case_studies/` |
| `tests/architecture/` | all 14 test modules and `boundaries.toml` |
| Database schema | all four migrations in `services/api/migrations/` (353 lines, 16 tables), read in full and transcribed in §23.2 |
| Governance docs | `docs/ARCHITECTURE_BOUNDARIES.md`, `docs/PBPK_MODELING_WORKFLOW.md` (MS-01), `docs/architecture/locked-files.json`, `docs/validation/requirements.yaml` |
| Run evidence | `validation/README.md`, `RUNS.md`, `FINDINGS.md`, `GUIDE.md`; the 2026-12-09 and 2026-12-11 walkthroughs; `validation/projects/03-midazolam-ddi/` |
| Contract | `docs/api/openapi.json` (programmatically analysed and rebuilt from the live app) |

### Examined substantially but not line by line

| Area | Coverage | What was not read |
|---|---|---|
| `packages/project-model/` (47 341 src lines, 116 modules) | **second pass:** `brief.py` (567 lines) read in full — its 52 fields, 4 groups, 9-value status model and 5 validation codes are §9.8; `plan.py`'s validator (`:653-838`) read in full — its 20 rules are §10.7; `dataroom/publish.py`'s blockers and publication record, `dataroom/assemble.py`'s decision constructors, `dataroom/model.py`'s stored models, `evidence.py`, `datasets.py`, `documents.py`, `requirements.py`, `feasibility.py`, `inputs.py`'s structure and `slot_readiness.py` read directly, with every frozen model's fields enumerated programmatically. First pass: every module catalogued; `map_artifact.py`, `delivery_map.py`, `mapping_cache.py`, `artifacts.py`, `store.py`, `workspace.py`, `audit.py`, `intake_store.py`, `evidence_register.py` and all eight YAML rulesets | the bodies of `review.py`, `brief_ops.py`, `data_plan.py`, `dataroom/clinical.py`, `dataroom/invitro.py` and `dataroom/assemble.py` beyond its decisions; the ledger and value-key modules |
| `services/api/` (41 437 lines, 74 modules, 19 routers) | **second pass:** every module's purpose read (§4.6), all 203 operations enumerated by tag with their request and response schemas resolved from the OpenAPI document (§23.8–§23.9). First pass: `auth.py`, `config.py`, `compliance/signatures.py`, `run_guard.py`, `escalations.py` read directly | the bodies of most routers, `views/` (20 modules), `results/`, `keycloak_admin.py`, `platform_settings.py`, and `delivery_routes.py` (2 120 lines) beyond its route list |
| `packages/data-intake/` (22 201 lines, 44 modules) | **second pass:** every module's purpose and size read, and the layered architecture (parse once → locate → resolve → map → read) set out in §4.6, including the redaction rule and the anchor format. First pass: `mapping_spec.py` read directly | the bodies of the format readers (`pdf.py` 957 lines, `mapping/execute.py` 924, `sheet_form.py` 615), `ocr.py`, `synthetic.py` |
| `apps/web/` (79 463 lines) | **second pass:** the 38 pages with their sizes, every component folder with its file and line counts, the whole of `lib/`, and the dependency list — which confirms there is no global store (§22.4). First pass: `app/projects/[projectId]/{map,run}/page.tsx` in full; `lib/api.ts`, `lib/hooks.ts`, `lib/run-plan.ts`, `proxy.ts`, `next.config.mjs`, `playwright.config.ts` | the bodies of the 274 components; of the 91 e2e specs, `dataroom-to-map.spec.ts` was characterised in detail and `slot-review.spec.ts` read and run |
| `packages/storage/` (2 509 lines, 8 modules + `db/`) | **second pass:** every module's purpose read and its role stated in §4.6; the ORM's table coverage and the four tables anything writes established by grep (§23.2) | the bodies of `part11.py` (614 lines) and `filestore.py` |
| `CHANGELOG.md` (≈340 000 tokens) | **searched with `grep` only, per the project's own rule**; the cited excerpts were read in context | the remainder |
| `docs/` (1 166 files) | the 10 canonical documents, `plans/TRACKER.md`, `CONTINUATION_PACKAGE.md` §4.1–§4.3, `SME_SIGNOFF.md`, `ARCHITECTURE_PACK.md`. **Second pass:** `plans/FS_TRACKER.md` (all 29 rows), `2026-12-11-fitting-strategist-design.md` in full, `-plan.md`'s row structure, `FS_FITTING_STRATEGIST.md` (the benchmark and its three tiers), `research/fitting-strategist/2026-12-11-brainstorm-inputs.md` (the G1–G21 register) and `research/fitting-patterns/coverage.md` (the case × scenario matrix) — §19.4–§19.5 | most of the 114 task briefs, the 58 plan files, the FS case folders themselves, `docs/product-experience-audit/`, `docs/admin-transformation/` |

### Not examined

| Area | Why |
|---|---|
| `design-review/` (332 files) | an archived UI exploration, not product code |
| `validation/benchmark/osp_reports/` | vendored **upstream** OSP evaluation reports, not this product's code or output |
| `validation/projects/0{1,2,4,5}` client deliveries (binary XLSX, PDF, DOCX, XPT) | synthetic client data; the README, `EXPECTED_RESULTS.md` and generators were read instead |
| `docs/research/fitting-patterns/` case library and `incoming/` full texts | third-party publications and extracted case records; the tracker rows describing them were read |
| `deploy/keycloak/themes/`, `apps/web/node_modules/`, `.venv/`, build output | not product logic |
| `reports/` contents beyond `case-studies/summary.json` | CI evidence from 2026-09-19, stale relative to HEAD |

### Material limitations on this inspection

1. **No engine was run.** Every statement about PK-Sim behaviour rests on the R source, the golden scripts, the
   harvested catalogue, the committed engine outputs and the repository's own run log. PK-Sim cannot run on the
   inspection host (macOS segfaults — §6.7).
2. **Live deployment state is unverifiable from the repository.** This mattered most for §15.5a: whether the
   single-factor-signature deviation was active on any server could not be determined from the source. It was settled
   **outside this document** by a read-only check of `adt-server` on 2026-12-16, recorded in the dated note in §15.5a
   — the deviation is reverted and no mis-recorded signature exists. Every other statement about a running deployment
   in this document remains repository-only: the engine identity, the image digest and the deployment mode a given
   server actually runs with are not verifiable here.
3. **Round-trip and benchmark results are not committed.** The per-pair numbers exist only as `CHANGELOG.md` prose; a
   reviewer must re-run CI on a Linux host to audit them (§6.5, R3).
4. **The test suites were run after the first pass, not during it.** During the inspection only
   `packages/pbpk-domain` was executed (874 passed, 1 skipped), and three architecture guardrails were re-implemented
   independently and verified. `make test` has since been run at this commit: **5 217 passed, 12 failed, 69 skipped**
   in 5 min 46 s on macOS, the 12 being a local-environment baseline that fails identically on a clean checkout (each
   a `FileNotFoundError` on a file the test's temporary repo does not copy). The browser suite runs in CI against the
   **stub** engine, so it proves the software path and nothing about the pharmacology.
5. **`CHANGELOG.md` was searched, not read.** Statements sourced from it are quoted with their line numbers, but the
   file as a whole was not reviewed, so earlier recorded results may exist that this document does not reflect.
6. **Agent behaviour was read, not exercised.** No LLM was called. Statements about what an agent produces come from
   its prompt, its output schema and its validation code, plus the recorded run log.
7. **The 46-dimension frame, the capability matrix and the readiness assessments (§§16–22) are a synthesis**, not an
   extraction: those concepts do not exist in the repository (§16 preamble). Every cell is sourced from primary
   evidence, but the *frame* is the specification's.

### Citation audit (2026-12-17)

Every citation in this document was resolved mechanically against the inspected commit, because a document whose
credibility rests on precise references is worth nothing if they do not resolve.

| Measure | Result |
|---|---|
| Distinct file paths cited | **536** |
| Line citations (`path:line`, `path:line-line`) | **658** |
| Line citations pointing beyond the end of their file at `6df04ff5` | **0** |
| Paths that do not exist at `6df04ff5` | 19, of which **15 are correct** and 4 were defects |

**The 15 correct ones are runtime outputs, not repository files** — `job.json`, `profiles.json`, `pi_result.json`,
`parameters.json`, `observed.json`, `vpc.json`, `occasion.json`, `rerun_all.R`, `golden.json`, `golden_report.json`,
`roundtrip.json`, `benchmark.json`, `run.json` and `v0001.json`. The document names them as things the engine, the
campaign or CI *produces*; §6.5's second caveat already says the result files are not committed.

**The four defects, found by this audit and corrected in place:**

1. **`reports/case-studies/summary.json` is not in the repository.** `reports/` is gitignored (`.gitignore:23`), so the
   file this document cited as evidence that a fixture run is recorded as a fixture exists only on the machine that
   produced it. §28.7 now says so and points at `modeler_contracts/runtime.py:60-85`, which is committed and proves
   the same thing. The directory map is annotated.
2. **`test_vpc.py` does not exist** — the VPC path is exercised by `services/orchestrator/tests/test_local_runner.py`
   and `test_vbe_s6.py`.
3. **`test_prediction.py` does not exist** — the only committed test importing `campaign.prediction` is
   `packages/pbpk-domain/tests/test_identifiability_loop.py`.
4. **`test_bioequivalence.py` does not exist** — the real files are `test_vbe.py`, `test_vbe_report.py` and
   `test_study_bioequivalence.py`.

All four were in §18's "Tests" column — the column that tells a reader where the verification evidence is — which is
the worst place for a citation to be wrong, and the reason this audit was worth running.

### Cross-check performed before finishing

All 29 required sections are present and in the specified order, and were re-checked after the second pass. All nine required Mermaid diagrams are present:
system architecture (§3.2), project lifecycle (§5.6), client data → MAP (§10.3), MAP → RUN execution (§12.2), agent
interactions (§13.3), PK-Sim engine integration (§6.2), parameter identification sequence (§8.1), data and artifact
relationships (§23.1), and the model evaluation lifecycle (§15.6). Each diagram was written from the code paths cited
beside it; where a documented capability is absent from the implementation, the diagram omits it and the text says so.
**What the second pass added and corrected** (see also the dated note at the head of this register). Added, none of it
required by the specification but each closing a gap the first pass left: **§4.5** the Data room module by module and
**§23.2** all 16 Postgres tables (the first pass documented the file-based persistence thoroughly and the relational
schema barely at all); **§4.6** the intake, storage and API subsystems; **§9.8–§9.10** the collected-field dictionary;
**§10.6–§10.7** the room's decisions, Send blockers and hand-off record, and the ModelPlan validator;
**§19.4–§19.5** the G1–G21 gap register and the approved fitting-strategist design; **§22.4** the web inventory; and
**§23.8–§23.9** request and response examples with the full operation inventory.

Corrected in the same pass, each against the code: **§16.6** claimed 21 FULL dimensions where its own list held 26 and
omitted dimension 42, and all 46 now reconcile (47 rows, because dimension 14 is deliberately counted twice); the Data
room was recorded as 14 018 lines where it is **16 403** across 34 Python modules; the four migrations were listed as
partly unexamined and have now been read in full; **test functions 3 506 → 3 510**; **locked files 79 → 80**;
**`MapScenario` fields 28 → 34**; **`ArtifactKind` members 16 → 15**; and MAP is expanded as **Modeling** Analysis
Plan, which is what `campaign/map.py:1` calls it. One finding was added that the first pass missed: **B14**, that
three of the five campaign action verbs are chosen but never executed.

**What this document's own change set is, and what moved under it.** The first pass added this file alone. The second
pass (2026-12-17) was published together with work that is *not* part of the inspection: the recounted status numbers
and the new §4.1 legend in `docs/CONTINUATION_PACKAGE.md`, the task-id allocation in `docs/plans/TRACKER.md`, the
rename of the benchmark's tier-1 case ids from `T1nn` to `O1nn` (which changed `validation/benchmark/case_schema.py`,
its manifest, one test module and five FS documents), and a Playwright teardown fix in
`apps/web/e2e/slot-review.spec.ts`.

**Several of those are documents this inspection quotes as evidence** — `CONTINUATION_PACKAGE.md`, `docs/plans/TRACKER.md`,
`CHANGELOG.md`, and the FS tracker, coverage matrix and fitting-strategist design, each cited repeatedly above. The
quoted *substance* is unchanged: the tracker's "Current focus" paragraph, §4.1's status words and the S7
row's own admission all read as this document reports them. But **the line numbers have moved** — inserting the legend
above the §4.1 table shifts every citation into that table, and the recount rewrote the figures §25.4 rows D-03 to
D-06 were written against. This is exactly why the header tells you to check out `6df04ff5` to follow a citation: at
that commit every one of them is true, and the corrections this document prompted are visible only after it.

**No locked or SME-governed file was touched** in any of that work, and **no code file this document cites as evidence
was changed**: `case_schema.py` and `slot-review.spec.ts` appear here only as records of the second pass, never as
inspection evidence. The inspection itself still modified nothing.

---

*End of document. Prepared by reading the repository at commit `6df04ff5e04474ea1049c39af50a9eaa6b8347a3`.
No source file was modified.*
