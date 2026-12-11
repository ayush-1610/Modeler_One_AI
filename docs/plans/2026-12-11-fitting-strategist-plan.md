# Fitting strategist, the core: implementation plan (proposed FS rows)

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to carry out this plan task by task. In this repo each row runs as its own task chat
> under the FS coordinator (`docs/plans/FS_TRACKER.md`), with a brief `docs/tasks/FS-<n>.md` written by that coordinator
> from the row below. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Modeler One fits like a PBPK modeller.
- A generated, signed fitting plan of mechanism alternatives is run by a plan runner.
- Evidence comes from every curve feature. Parameters are added stepwise after a sensitivity and identifiability
  check.
- There are five classes of loud stop.
- The core closes gaps G4–G6 and G14–G18, and its proof is the OSP metformin model at tier 0 and tier 1.

**Architecture:**
- **New, unlocked modules** carry the new logic:
  - the mechanism catalog (versioned YAML and a loader);
  - evidence signals;
  - structure variants;
  - the fitting plan and its generator;
  - identifiability;
  - stops;
  - a plan runner in the orchestrator.
- **Locked files change only where they must,** each in its own owner-approved PR:
  - `pksim_paths.py`, for new fittable paths;
  - `campaign/map.py`, for the plan in the MAP, amendments and resume;
  - `split.py`, for the selection role;
  - the harvested `golden/catalog.json`;
  - MS-01, the v2 switch.
- **The existing machinery is reused:** simulate, parameter identification, sensitivity, evaluate, acceptance and the
  local runner.

**Tech stack:** Python 3.12 frozen pydantic, the orchestrator's `LocalExecutor` (the backend in use), OSP parameter
identification 2.2.0 via `run_pi.R`, the `sensitivity` task of `run_job.R`, YAML rulesets, and pytest. Engine tests run
on real PK-Sim (Docker on the Mac, or the server).

**Spec:** `docs/plans/2026-12-11-fitting-strategist-design.md` (approved by the owner 2026-12-11, `3adab4e0`). Section
numbers below (§6.2 …) are the spec's. The FS benchmark rules are in `docs/plans/FS_FITTING_STRATEGIST.md`.

**Status:** proposed. The FS coordinator owns the FS rows and files. It adds these rows as `proposed` and starts none
before the owner approves them. This chat edits no FS file.

**Deviation from superpowers:writing-plans, recorded here:** as with the T73–T90 plan, this plan is at task level.
Each row gives its files, interfaces, the failing tests (names and assertions), its risk and dependencies. The task
chat writes its own code steps, test first, as `docs/tasks/README.md` says.

## Global constraints

- **Hard rule: never silently wrong.**
  - Every stop has exactly one of five classes: `data_missing`, `not_expressible`, `not_identifiable`,
    `needs_decision`, `run_problem`.
  - Every stop names the structure needed and its evidence.
  - Every value has a physiological justification and a source.
  - "No rule matched" can never be an outcome.
- **Bounds** are physiological with a source, or a cited empirical range labelled
  `empirical, no physiological limit` (e.g. EMA 2018: 10-fold CYP, 30-fold transporters). They are never "0.1–10×"
  without a source.
- **Engine names only.** PK-Sim names, paths and units are harvested from the engine or the golden snapshots, never
  invented. A path no library PI and no engine harvest confirms is not used.
- **Real PK-Sim only.** A fit or a case counts only on real PK-Sim. The stub, analytical and scripted engines are test
  fixtures.
- **Locked files** (`docs/architecture/locked-files.json`) change only in their own PR, with the owner's approval, a
  CHANGELOG entry and refreshed hashes (`UPDATE_LOCKED=1 uv run pytest tests/architecture/test_locked_files.py`). This
  covers `cpf/models.py`, `cpf/build.py`, `snapshot/builder.py`, `reference/osp_import.py`, `pksim_paths.py`,
  `campaign/map.py`, `campaign/split.py`, `diagnostics.py`, `acceptance.py`, `m15.py`, `r/*.R`, `golden/**`,
  `registry.yaml`, `rulesets/*.yaml` and `docs/PBPK_MODELING_WORKFLOW.md`.
- **Science content stays `UNVERIFIED`** until the SME signs: the catalog, signal thresholds, the tie-break order and
  bounds. Its version is bumped on every change, and its questions go to `docs/SME_SIGNOFF.md`.
- **"Base" does not change** (spec §3):
  - every tier-0 round trip that passes today still passes, identically;
  - acceptance, the split (except the new role), the M15 and reproducibility gates, the audit chains and signatures
    behave as today.
- **MAPs signed under MS-01 v1.4 keep the old diag-rules loop** until re-signed under v2. The old loop is removed only
  after the FS-06 baseline has run (FS-24).
- **Benchmark rules hold** (FS tracker decisions):
  - 1 in 4 cases held out, picked by the owner;
  - criteria frozen by hash before a run;
  - `criteria_changes` only against a dated owner decision.
- **Project rules from `CLAUDE.md`:**
  - layers point down only;
  - frozen pydantic;
  - `@pytest.mark.req("FS-xx")`;
  - a CHANGELOG entry per behaviour change, with science always recorded;
  - `make test` and `make lint` green;
  - branch from `origin/main` and merge back to `main`.

## Review focus

These are inputs the spec implies but tests easily miss. Each has its test in the row named.

1. **A study too sparse for a signal** (fewer than 3 points in the terminal phase, one dose level only, no fed arm).
   The signal is `observable=False` with the reason, never a number from too few points, and the plan says which
   mechanisms it leaves unseparated. Test in FS-12.
2. **One alternative's build or engine run fails** while others succeed. That alternative records `run_problem` and the
   others continue; the stage does not stop for all. Test in FS-21.
3. **A signed amendment arrives while a campaign is running.** The running stage finishes or stops cleanly, and the
   resume starts at the first stage the amendment changes, with the new plan version recorded for that stage. Test in
   FS-20.
4. **No literature** (air-gapped install, or a lookup that fails). The plan is generated from the delivery and the
   catalog, its first page says literature was not available, and no alternative rests on an AI draft alone. Test in
   FS-19.
5. **An OSP model for the drug that fails its tier-0 round trip.** It is not used as the first alternative; the plan
   says why and names the failing pairs. Test in FS-18.

---

## Phase A: the catalog and the evidence

### FS-10: The mechanism catalog: schema, loader, checks

**Why:** the knowledge lives as tested data in one place (spec §6.2), so a rule is never added per drug in code (P6).

**Files:**
- Create: `packages/pbpk-domain/src/pbpk_domain/mechanisms/catalog.py`
- Create: `packages/pbpk-domain/src/pbpk_domain/mechanisms/README.md` (governance)
- Test: `packages/pbpk-domain/tests/test_mechanism_catalog.py`

**Interfaces** (all frozen pydantic):
- `Source(kind: Literal["doi","pmid","url","osp","delivery","regulatory"], ref: str, quote: str = "")`
- `Signature(signal: SignalId, direction: Literal["low","high","present","absent"], min_size: float | None = None, needs: tuple[str, ...] = ())`
  - `SignalId` is imported from FS-12. Until FS-12 merges it is defined here, and FS-12 moves it.
- `Realisation(kind: Literal["parameter","process","method","simulation_value","kinetics"], pksim: dict[str, str], expressible: bool, gap: str = "")`
- `MechanismParameter(id: str, unit: str, start_source: Source, lower: float, upper: float, bound_kind: Literal["physiological","empirical"], bound_source: Source, reason: str, scale: Literal["linear","log"] = "log")`
- `Mechanism(id: str, family: Literal["distribution","elimination","absorption","formulation","binding","interaction","population","large_molecule"], name: str, signatures: tuple[Signature, ...], reason: str, sources: tuple[Source, ...], realisation: Realisation, parameters: tuple[MechanismParameter, ...], identifiability: str = "", cases: tuple[str, ...] = (), version: str)`
- `Catalog(version: str, status: Literal["UNVERIFIED","VERIFIED"], mechanisms: tuple[Mechanism, ...])`, with methods
  `.get(id) -> Mechanism` and `.matching(signals) -> tuple[Mechanism, ...]`.
- `catalog() -> Catalog`, cached. It reads `pbpk_domain/mechanisms/*.yaml`.
- `check_catalog(cat: Catalog, *, harvested: Mapping[str, Any]) -> list[str]`. It returns problems:
  - a `realisation.pksim` name not in `golden/catalog.json` while `expressible=True`;
  - a bound without `bound_source`;
  - `bound_kind == "empirical"` whose `reason` lacks the label `empirical, no physiological limit`;
  - a parameter id not in `registry.yaml`.

**Done when:**
```python
def test_loader_reads_versioned_unverified_set(): ...      # status "UNVERIFIED", version "0.1"
def test_check_refuses_unharvested_name(): ...             # expressible=True + name not in catalog.json → problem
def test_check_refuses_bound_without_source(): ...
def test_empirical_bound_needs_label(): ...
def test_matching_by_signature(): ...                      # signals {thalf_ratio high, flip_flop present} → absorption-window entry first
def test_check_runs_in_make_test_on_the_real_catalog(): ...# check_catalog(catalog(), harvested=golden catalog) == []
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG, FS row, merge.

Risk: normal. Model: Opus. Depends on: —.

### FS-11: Catalog v0.1 content: the core mechanisms and metformin's

**Why:** the first knowledge. `diag_rules.yaml` and `fit_bounds.yaml` move into entries with sources (spec §6.10).

**Files:**
- Create the YAML in `packages/pbpk-domain/src/pbpk_domain/mechanisms/`, one file per family.
- Create `docs/research/fitting-strategist/catalog-0.1-review.md`, the owner's review sheet.

**Content:**
- Every parameter target in `diag_rules.yaml` v0.7 and every range in `fit_bounds.yaml` v0.2 becomes an entry with
  sources, or is listed as dropped with the reason.
- Metformin's mechanisms are added, each with sources:
  - passive transcellular permeability;
  - the partition method switch (five PK-Sim methods);
  - the cellular permeability method;
  - glomerular filtration;
  - renal secretion (OCT2 basolateral uptake + MATE1 apical efflux, MM);
  - hepatic uptake (OCT1, MM);
  - intestinal apical uptake (PMAT, Hill);
  - the absorption window (no colonic absorption: colon solubility 0);
  - gut-cell permeability (segment `P (intracellular->interstitial)`);
  - EHC.
- Source of the realisations: the OSP metformin model (`golden/fixtures/Metformin-Model.json`, OSP 5586d01d) and
  Hanke 2020 (doi:10.1007/s40262-020-00896-w).
- Entries the builder cannot yet express carry `expressible: false, gap: G#`.

**Done when:**
- `test_check_runs_in_make_test_on_the_real_catalog` (FS-10) passes;
- `test_every_diag_rule_target_is_an_entry_or_dropped` passes;
- `test_metformin_entries_cite_osp_and_hanke` passes;
- the owner approves the review sheet, and the SME questions go to `docs/SME_SIGNOFF.md`.

- [ ] Tests fail. - [ ] Write entries; owner approves. - [ ] Green. - [ ] CHANGELOG (science), FS row, merge.

Risk: science. Model: Opus. Depends on: FS-10.

### FS-12: Evidence signals, all computed

**Why:** half of today's evidence is never set (G15). Each signal is defined once, with its threshold, and tested
(spec §6.3).

**Files:**
- Create: `packages/pbpk-domain/src/pbpk_domain/campaign/evidence.py`. It is not locked; `diagnostics.py` is locked
  and is not changed.
- Create: `packages/pbpk-domain/src/pbpk_domain/rulesets/evidence_signals.yaml` (thresholds, UNVERIFIED, SME)
- Test: `packages/pbpk-domain/tests/test_evidence_signals.py`

**Interfaces:**
- `SignalId = Literal["auc_ratio","cmax_ratio","tmax_ratio","thalf_ratio","early_bias","late_bias","lag","secondary_peak","dose_proportionality","accumulation_ratio","fed_fasted_shift","iv_oral_consistency","flip_flop"]`
- `Signal(id: SignalId, study: str, value: float | None, observable: bool, direction: Literal["low","high","present","absent","none"], reason: str = "")`
- `evidence_signals(simulated: Mapping[str, SimulatedProfile], observed: Mapping[str, ObservedPK], *, studies: Sequence[StudyPK], absorption_sensitivity: Mapping[str, float] | None = None, thresholds: Mapping[str, float] | None = None) -> tuple[Signal, ...]`
  - `SimulatedProfile`, `ObservedPK` and `StudyPK` are imported from `campaign/evaluate.py:32,42,93`.
  - `flip_flop` is `present` when the terminal slope's sensitivity to absorption parameters (from
    `absorption_sensitivity`, FS-17) exceeds the threshold. With no sensitivity it is `observable=False`.

**Done when:**
```python
def test_metformin_like_tail_flags_flip_flop(): ...    # synthetic oral profile, t½ ratio 3.4, sensitivity 0.8 → thalf high, flip_flop present
def test_secondary_peak_detected(): ...                # profile with a second maximum ≥ threshold → present
def test_sparse_terminal_phase_not_observable(): ...   # Review focus 1: 2 terminal points → observable False, reason given
def test_single_dose_level_dose_proportionality_not_observable(): ...
def test_fed_fasted_shift(): ...                       # fed arm tmax +2 h → high
def test_thresholds_from_ruleset_unverified(): ...
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG (science: thresholds), FS row, merge.

Risk: science. Model: Opus. Depends on: —.

## Phase B: the engine can build and fit what metformin needs

### FS-13: Harvest the engine's names for the core structures (G20)

**Why:** the harvested catalog came from 4 models and lacks the Hill process and the PK-Sim Standard partition method.
New structures need engine-confirmed names (CLAUDE.md).

**Files:**
- Modify: `services/engine-worker/scripts/harvest_catalog.sh` to add Metformin and the other golden fixtures to
  `MODELS`. This file is not locked.
- Modify: `services/engine-worker/golden/catalog.json`, regenerated (locked: owner-approved PR).
- Test: the existing catalog tests, plus `packages/pbpk-domain/tests/test_harvested_catalog_core.py`.

**Done when:**
```python
def test_catalog_has_hill_transport(): ...        # "ActiveTransportSpecific_Hill" in process_types with its parameter names
def test_catalog_has_five_partition_methods(): ...# the five PK-Sim cellular partition methods, names exact
def test_catalog_has_cellular_permeability_methods(): ...
def test_existing_entries_unchanged(): ...        # every name present before is identical after
```
Also: the regeneration ran on the real engine (ospsuite 12.4.4), and the engine version and date are in the JSON.

- [ ] Tests fail. - [ ] Run the harvest on the engine (Docker on the Mac). - [ ] Green; owner approves the locked diff. - [ ] CHANGELOG, refresh hashes, FS row, merge.

Risk: normal (locked data). Model: Sonnet. Depends on: —.

### FS-14: Structure variants, and every chosen action runs (G14, G6, G17)

**Why:**
- `branch`, `switch` and `switch_algorithm` are chosen but never executed: the round re-simulates the same CPF (P4).
- The optimiser never changes.
- The multi-start is sized for 40 evaluations while the spec says 200.

**Files:**
- Create: `packages/pbpk-domain/src/pbpk_domain/campaign/variants.py`
- Modify: `services/orchestrator/src/modeler_orchestrator/campaign_activities.py`: `build_round_snapshot` (l.428),
  `FIT_OPS` (l.222), `_build_fit_request` (l.297), `FIT_EVALUATIONS_PER_START` (l.69).
- Modify: `packages/pbpk-domain/src/pbpk_domain/cpf/build.py`, l.556-562, so it validates calculation methods
  against the harvested catalog (locked: owner-approved PR).
- Test: `packages/pbpk-domain/tests/test_structure_variants.py`, `services/orchestrator/tests/test_actions_execute.py`

**Interfaces:**
- `StructureChange(kind: Literal["method","kinetics","simulation_value","process_on","process_off"], target: str, value: str | float | None = None)`
- `NotExpressible(Exception)` with `gap: str`
- `apply_changes(cpf: CPF, changes: Sequence[StructureChange], *, harvested: Mapping[str, Any]) -> CPF`. It raises
  `NotExpressible` for a name the harvested catalog lacks.
- `build_fit_spec(..., algorithm=...)` receives the algorithm chosen by `switch_algorithm`. `max_evaluations` and the
  multi-start sizing agree, from one constant.

**Done when:**
```python
def test_branch_partition_method_builds_new_method(): ...   # snapshot calculation method == "Cellular partition coefficient method - PK-Sim Standard"
def test_unknown_method_not_expressible(): ...               # raises NotExpressible(gap="G6")
def test_switch_algorithm_reaches_fit_spec(): ...            # fit spec "algorithm" == "DEoptim"
def test_chosen_action_never_resimulates_unchanged(): ...    # every op in diag_rules 0.7 changes the CPF or the fit spec, or raises NotExpressible
def test_multistart_sized_for_max_evaluations(): ...
def test_tier0_roundtrips_unchanged(): ...                   # the five tier-1 models' round-trip inputs identical before/after
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] `/code-review` high. - [ ] CHANGELOG (science), FS row, merge.

Risk: science. Model: Opus. Depends on: FS-13.

### FS-15: Transporters with Hill kinetics are fittable (G4)

**Why:** PMAT (Hill) is metformin's intestinal uptake. Hill parameters raise in `pksim_paths.py` because no harvested
PI path exists.

**Files:**
- Modify: `packages/pbpk-domain/src/pbpk_domain/pksim_paths.py:38-92` (locked: owner-approved PR).
- Modify: `process_bindings.py`.
- Engine check: a short R or ospsuite probe in `services/engine-worker/scripts/` (not locked). It reads the PI path of
  a Hill parameter from a PK-Sim simulation, so the path is harvested, not guessed.
- Test: `packages/pbpk-domain/tests/test_pksim_paths_hill.py`, plus an engine test
  `services/engine-worker/tests/test_hill_fit_engine.py`, marked `engine`.

**Done when:**
```python
def test_hill_vmax_path_matches_engine_probe(): ...   # path for transp.PMAT.vmax == the probe's recorded path (fixture written by the probe run)
def test_hill_coefficient_fittable(): ...
def test_mm_paths_unchanged(): ...
```
Also: the engine test runs a 1-parameter PI on PMAT Vmax in the metformin model on real PK-Sim, and it converges with
a finite estimate.

- [ ] Probe on the engine. - [ ] Tests fail. - [ ] Implement; owner approves the locked diff. - [ ] Green incl. engine test. - [ ] CHANGELOG (science), hashes, FS row, merge.

Risk: science. Model: Opus. Depends on: FS-13.

### FS-16: Regional absorption: simulation-level fits and the colon switch (G5)

**Why:** metformin's absorption window comes from segment gut-cell permeabilities and colon solubility 0. Neither is
fittable today (simulation-level paths raise).

**Files:**
- Modify: `pksim_paths.py` (locked) to add a Simulation branch returning `binding.parameter`.
- Modify: `packages/pbpk-domain/src/pbpk_domain/fit_spec.py:166-199`. Paths are limited to simulations matching
  `binding.route`, and paths a study fixes are skipped.
- Modify: `variants.py` (FS-14) to add `process_off` and `simulation_value` changes for the colon switch.
- Test: `packages/pbpk-domain/tests/test_fit_spec_simulation_level.py`, plus an engine test, marked `engine`.

**Interfaces:**
- The 11 gut-segment `P (intracellular->interstitial)` paths fit as one `FitGroup` (`cpf/models.py:64`), with a
  catalog bound and source (FS-11).
- `StructureChange(kind="simulation_value", target="Organism|Lumen|{ColonDescendens,ColonSigmoid,Rectum}|<compound>|Solubility", value=0.0)`
  is the colon switch: a structure, never a fit (0 cannot be log-scaled).

**Done when:**
```python
def test_sim_level_path_route_filtered(): ...        # oral-only path absent from IV simulations' parameter list
def test_segment_group_one_parameter(): ...          # 11 paths, one estimated value
def test_colon_switch_sets_three_paths_to_zero(): ...
def test_study_fixed_value_not_fitted(): ...
```
Also: an engine PI on the segment group runs on real PK-Sim.

- [ ] Tests fail. - [ ] Implement; owner approves the locked diff. - [ ] Green incl. engine test. - [ ] CHANGELOG (science), hashes, FS row, merge.

Risk: science. Model: Opus. Depends on: FS-14, FS-15 (both touch `pksim_paths.py`: run after FS-15).

### FS-17: Sensitivity and identifiability inside the fit loop (G18)

**Why:** fits are chosen by rule, not by sensitivity. The identifiability checks are never fed (PI review). The
literature and EMA require both.

**Files:**
- Create: `packages/pbpk-domain/src/pbpk_domain/campaign/identifiability.py`. Check `test_identifiability.py`'s module
  first: if an identifiability module exists, extend it rather than duplicate it.
- Create: `services/orchestrator/src/modeler_orchestrator/identifiability_activities.py`
- Test: `packages/pbpk-domain/tests/test_identifiability_loop.py`, `services/orchestrator/tests/test_identifiability_activities.py`

**Interfaces:**
- `sensitivity_job(snapshot_uri: str, parameter_paths: Sequence[str], *, variation_range: float = 0.1) -> EngineJob`
  uses the existing `run_job.R` `sensitivity` task (l.286-303).
- Rows come from `prediction.parse_sensitivity` (`campaign/prediction.py:121`).
- `IdentifiabilityResult(identifiable: tuple[str, ...], insensitive: tuple[str, ...], correlated: tuple[tuple[str, str, float], ...])`
- `identifiable_set(sensitivity: Sequence[SensitivityRow], correlations: Sequence[tuple[str, str, float]], *, min_sensitivity: float, max_abs_r: float = 0.95) -> IdentifiabilityResult`
  - Correlations come from `pi_result.json` `correlations[{a,b,r}]`.
- `profile_jobs(fit_spec: dict, parameter: str, grid: Sequence[float]) -> list[EngineJob]`. These are repeated PI runs
  with that parameter fixed at each grid value. No R change.
- `profile_flat(objectives: Sequence[float], *, delta: float) -> bool`
- `absorption_sensitivity(rows) -> Mapping[str, float]`, which feeds FS-12's `flip_flop`.

**Done when:**
```python
def test_insensitive_parameter_excluded(): ...
def test_correlated_pair_reported_not_both_fitted(): ...   # r 0.97 → correlated, only the more sensitive identifiable
def test_profile_flat_detects_non_identifiable(): ...
def test_profile_jobs_fix_one_parameter(): ...
def test_sensitivity_job_uses_existing_task(): ...
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG (science), FS row, merge.

Risk: science. Model: Opus. Depends on: —.

## Phase C: the plan

### FS-18: The fitting plan model and its code generator

**Why:** the plan is generated from the drug's data and the rules (decision 3), with the OSP structure first when it
exists and passes tier 0 (decision 6).

**Files:**
- Create: `packages/pbpk-domain/src/pbpk_domain/campaign/fitting_plan.py`
- Test: `packages/pbpk-domain/tests/test_fitting_plan.py`

**Interfaces:**
- `DataInventory(studies: tuple[InventoryStudy, ...])`, where
  `InventoryStudy(id: str, route: Literal["oral","iv","other"], doses: tuple[float, ...], fed: bool | None, ddi: bool, genotype: str = "", population: str = "", sampling_h: float, role: str)`
- `OspStructure(model_id: str, commit: str, changes: tuple[StructureChange, ...], tier0_passed: bool, tier0_notes: tuple[str, ...])`
- `Alternative(id: str, mechanisms: tuple[str, ...], changes: tuple[StructureChange, ...], parameters: tuple[str, ...], reason: str, sources: tuple[Source, ...], expressible: bool, gap: str = "", origin: Literal["catalog","osp_model","project_only"])`
- `PlanStage(stage: Literal["S1","S2","S3","SM","SJ"], base: tuple[StructureChange, ...], alternatives: tuple[Alternative, ...], improvement_threshold: float, held_out: tuple[str, ...], selection: tuple[str, ...], time_estimate_s: float)`
- `RejectedDraft(text: str, reason: str)`
- `FittingPlan(version: str, catalog_version: str, stages: tuple[PlanStage, ...], tie_break: tuple[Literal["independent_support","fewer_parameters","selection_studies","stop"], ...], literature_available: bool, sources_used: tuple[Source, ...], rejected: tuple[RejectedDraft, ...], content_sha256: str)`
- `generate_fitting_plan(inventory: DataInventory, *, model_risk: str, catalog: Catalog, osp: OspStructure | None = None, lookups: Sequence[Mapping[str, Any]] = ()) -> FittingPlan`
- `stage_section_sha256(plan: FittingPlan, stage: str) -> str`, used by FS-20 for resume.

**The order** follows the experts (spec §6.4):
1. S1 disposition, on IV data where it exists;
2. S2 absorption;
3. S3 formulation and fed;
4. SM and SJ.

DDI, genotype and population studies stay validation unless an alternative needs a parameter with no in vitro value
(spec §6.4). The OSP alternative is first only if `osp.tier0_passed`. Otherwise `rejected` holds it, with the failing
pairs.

**Done when:**
```python
def test_metformin_inventory_osp_first(): ...           # osp tier0_passed → S2 alternatives[0].origin == "osp_model"
def test_failed_tier0_osp_rejected_with_reason(): ...    # Review focus 5
def test_no_iv_data_disposition_from_catalog_says_so(): ...
def test_unexpressible_alternative_kept_and_flagged(): ...
def test_plan_hash_changes_per_stage_only(): ...
def test_tie_break_order_default(): ...                  # ("independent_support","fewer_parameters","selection_studies","stop")
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG (science), FS row, merge.

Risk: science. Model: Opus. Depends on: FS-10, FS-14.

### FS-19: AI drafting from the literature, with code checks

**Why:** literature names a drug's transporters and enzymes (decision 6). The AI drafts; code checks; lookups are
frozen; nothing rests on the AI alone (spec §6.4).

**Files:**
- Create: `services/agents/src/modeler_agents/plan_drafter.py`
- Test: `services/agents/tests/test_plan_drafter.py`

**Interfaces:**
- `draft_alternatives(model: ChatModel, compound: str, *, catalog: Catalog, lookup: Callable[[str], Mapping[str, Any]] | None, log_step) -> tuple[tuple[Alternative, ...], tuple[RejectedDraft, ...]]`
- Every draft passes `check_draft(draft, *, catalog, resolve: Callable[[Source], bool]) -> str | None`. It returns
  `None` for OK, else the reason:
  - the source resolves;
  - the mechanism is in the catalog;
  - it is expressible or flagged;
  - its values are inside the catalog's bounds.
- Lookups are frozen per (query, source, version). Use T86's `FrozenLookup` when it is on `main`; until then, freeze
  in `<root>/<tenant>/lookups/` with the same fields.

**Done when:**
```python
def test_unresolvable_source_rejected(): ...
def test_mechanism_not_in_catalog_rejected_as_proposal(): ...
def test_value_outside_bounds_rejected(): ...
def test_no_literature_plan_says_so(): ...      # Review focus 4: lookup None → literature_available False, no AI-only alternative
def test_frozen_lookup_replayed(): ...          # second call makes no request
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG, FS row, merge.

Risk: normal. Model: Opus. Depends on: FS-18.

### FS-20: The signed plan in the MAP, amendments, resume per stage

**Why:** the plan is a section of the MAP, signed with it (Part 11). It changes only by a signed amendment, and the
campaign resumes from the first stage the amendment changes (spec §6.5).

**Files:**
- Modify: `packages/pbpk-domain/src/pbpk_domain/campaign/map.py` (locked: owner-approved PR):
  - `MapDocument` (l.347) gains `fitting_plan: FittingPlan | None = None`, in `content_sha256`;
  - `revise` (l.418) records `amends_stages`.
- Modify: `services/api/src/modeler_api/plan_api.py`: `sign_plan` (l.606) plus a new amendment route;
  `docs/api/openapi.json`.
- Modify: `services/orchestrator/src/modeler_orchestrator/local_runner.py`: resume (l.566-588) per stage by
  `stage_section_sha256`.
- Modify: `packages/project-model/src/modeler_project/plan.py`: `map_from_plan` (l.1151) puts the generated plan in.
- Test: `packages/pbpk-domain/tests/test_map_fitting_plan.py`, `services/api/tests/test_fitting_plan_amend.py`,
  `services/orchestrator/tests/test_resume_after_amendment.py`

**Done when:**
```python
def test_plan_in_map_hash(): ...
def test_amendment_needs_step_up(): ...                 # as sign_plan: ensure_step_up + sign_after_step_up(record_type "map-deviation")
def test_resume_keeps_unchanged_stages(): ...           # S1 section unchanged → S1 results kept; S2 rerun; plan version per stage recorded
def test_amendment_during_running_stage(): ...          # Review focus 3
def test_project_only_alternative_labelled(): ...       # added by amendment → origin "project_only", "UNVERIFIED" in the record
def test_v14_map_without_plan_unchanged(): ...          # a MAP with fitting_plan None hashes and runs as before
```
- [ ] Tests fail. - [ ] Implement; owner approves the locked diff. - [ ] Green. - [ ] `/code-review` + `/security-review`. - [ ] CHANGELOG, openapi, hashes, FS row, merge.

**Note for T92** (three-screen product): the MAP screen shows the fitting plan for signing:
- each stage's base and its alternatives in order;
- each alternative's reason and sources, and the flags `expressible` / `gap` / `origin`;
- the rejected drafts with their reasons;
- the tie-break order;
- `literature_available`;
- the time estimate.

The field names are those of `FittingPlan` (FS-18). The amendment flow uses the same step-up as signing.

Risk: security. Model: Opus. Depends on: FS-18.

## Phase D: the runner, the stops, the record

### FS-21: The plan runner: ranked alternatives, stepwise fitting, tie-break

**Why:** the modeller's loop (spec §6.6) replaces "the first permitted rule action". The fitted set accumulates (G16).

**Files:**
- Create: `services/orchestrator/src/modeler_orchestrator/plan_runner.py`
- Create: `packages/pbpk-domain/src/pbpk_domain/campaign/stops.py`, with the `StopClass` and `Stop` types only. FS-22
  adds the classification and the records.
- Modify: `local_runner.py` `_run_stage` (l.620). It delegates to the plan runner when the signed MAP has a
  `fitting_plan`; otherwise it runs today's loop unchanged.
- Test: `services/orchestrator/tests/test_plan_runner.py`, using `ScriptedExecutor` / `FullStubEngine` for logic. An
  engine test, marked `engine`, runs the OSP metformin S2 stage on real PK-Sim.

**Interfaces:**
- `StopClass = Literal["data_missing","not_expressible","not_identifiable","needs_decision","run_problem"]` and
  `Stop(stop_class: StopClass, missing: str, structure_needed: str, evidence: tuple[Signal, ...], options: tuple[str, ...])`
  live in `stops.py`.
- `run_plan_stage(executor: LocalExecutor, request: StageRequest, stage: PlanStage, *, budget_s: float) -> StageOutcome`
- `rank_alternatives(stage: PlanStage, signals: Sequence[Signal], catalog: Catalog) -> tuple[tuple[Alternative, str], ...]`.
  Each pairs the alternative with its rank reason; contradicted alternatives are skipped with the reason.
- `stepwise_fit(executor, alternative: Alternative, *, identifiability: IdentifiabilityResult, threshold: float) -> AlternativeResult(alternative_id, fitted: tuple[str, ...], estimates: Mapping[str, float], objective: float, at_bound: tuple[str, ...], accepted: bool, stop: Stop | None)`
- `tie_break(results: Sequence[AlternativeResult], order: Sequence[str], catalog: Catalog) -> TieOutcome(chosen: str | None, carried: tuple[str, ...], reason: str)`
- **Parallel runs.** Alternatives run in parallel within `engine_cores`. A failing alternative records
  `Stop(stop_class="run_problem")`, and the others continue.

**Done when:**
```python
def test_parameters_accumulate(): ...                  # round 2 fits {perm, pmat.vmax}, not {pmat.vmax}
def test_non_identifiable_removed(): ...
def test_at_bound_is_a_stop_not_a_result(): ...
def test_tie_break_prefers_independent_support(): ...  # OSP-backed alternative wins an equal objective
def test_tie_carried_to_selection(): ...
def test_one_alternative_engine_failure_others_continue(): ...   # Review focus 2
def test_v14_map_runs_old_loop(): ...                  # no fitting_plan → diagnose_round/choose_action path unchanged
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green incl. engine test. - [ ] `/code-review` high. - [ ] CHANGELOG (science), FS row, merge.

Risk: science. Model: Opus. Depends on: FS-12, FS-14, FS-17, FS-20.

### FS-22: Five stop classes, the named structure, and the record

**Why:** never silently wrong (decision 4, spec §6.7, §6.9). Every stop is one of five classes, with the structure
needed and the evidence. Every decision is audited and reaches the M15 report.

**Files:**
- Modify: `packages/pbpk-domain/src/pbpk_domain/campaign/stops.py` (created in FS-21), adding `classify_stop`.
- Modify:
  - `packages/storage/src/modeler_storage/records.py` (l.161-168): `EscalationRecord` gains `stopClass`,
    `structureNeeded`, `missing`;
  - `local_runner.py` `CampaignArtifactWriter.record_escalation` (l.423);
  - `dom/report/campaign_mar.py` `assemble_campaign_mar` (l.238). It shows the alternatives considered, the objective,
    optimiser and error model, each estimate's precision, the sensitivity on optimised parameters, rejected
    alternatives and stops.
- Modify: `docs/api/openapi.json`.
- Test: `packages/pbpk-domain/tests/test_stops.py`, `services/orchestrator/tests/test_stop_records.py`,
  `packages/pbpk-domain/tests/test_campaign_mar_alternatives.py`

**Interfaces:**
- `Stop` and `StopClass` come from FS-21.
- `classify_stop(*, results: Sequence[AlternativeResult], signals: Sequence[Signal], catalog: Catalog, plan_stage: PlanStage) -> Stop`.
  It implements the mapping table of spec §6.7: at bound, all alternatives tried, VPC or S5 failure.
- The local path gains audit rows (`round.recorded`, `escalation.opened`), as the Temporal path has.

**Done when:**
```python
def test_no_rule_matched_impossible(): ...           # every runner exit yields a Stop with one of 5 classes or PASSED
def test_unmatched_evidence_is_class_1_or_2(): ...
def test_budget_out_is_run_problem(): ...
def test_escalation_record_has_class_and_structure(): ...
def test_mar_lists_rejected_alternatives_and_precision(): ...
def test_local_runner_writes_audit_rows(): ...
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] `/code-review` high. - [ ] CHANGELOG (science), openapi, FS row, merge.

Risk: science. Model: Opus. Depends on: FS-21.

**Note for T92** (three-screen product): the Run screen shows `stopClass`, `structureNeeded` and `missing`. The field
names are fixed here.

### FS-23: The "selection" data role

**Why:** studies that break a tie are not final validation (owner, 2026-12-11; MS-01; EMA).

**Files:**
- Modify: `packages/pbpk-domain/src/pbpk_domain/campaign/split.py` (locked: owner-approved PR):
  `Assignment` (l.42) gains `SELECTION`.
- Modify: `packages/pbpk-domain/src/pbpk_domain/acceptance.py:28` (locked): `Role` gains `"selection"`. Selection is
  never counted as validation.
- Modify: `campaign_activities.py:793`, where roles are mapped.
- Modify: `modeler_project/plan.py:75` (`Role`), and the M15 report labels.
- Test: `packages/pbpk-domain/tests/test_split_selection.py`

**Done when:**
```python
def test_selection_never_counts_as_validation(): ...
def test_report_says_when_no_final_validation_left(): ...
def test_existing_splits_unchanged(): ...            # every split computed today is identical
```
- [ ] Tests fail. - [ ] Implement; owner approves the locked diff. - [ ] Green. - [ ] CHANGELOG (science), hashes, FS row, merge.

Risk: science. Model: Opus. Depends on: —.

### FS-24: MS-01 v2 and the switch

**Why:** the signed plan becomes the decider. Today's loop stays only for v1.4 MAPs and the FS-06 baseline, so there
are never two deciders for one MAP (P5).

**Files:**
- Modify: `docs/PBPK_MODELING_WORKFLOW.md`, MS-01 v2 (SME-governed: owner approval, UNVERIFIED). The stage frame stays;
  the decider becomes the signed plan; §2.2's bounds move to the catalog.
- Modify: `campaign/map.py` (`MS01_VERSION`, l.90; locked).
- Retire, after FS-06 has run: `fit_bounds.yaml` and its mirror test (`packages/project-model/tests/test_estimation.py`).
- The old loop's code is removed in a later row, once no v1.4 MAP is in use.
- Test: `packages/pbpk-domain/tests/test_ms01_v2.py`

**Done when:**
```python
def test_new_maps_carry_v2_and_a_plan(): ...
def test_v14_maps_keep_old_loop(): ...               # Review focus: a person's reasoned bound in a v1.4 MAP still applies there
def test_v2_map_bound_change_is_an_amendment(): ...  # a person's bound in a v2 MAP only by signed amendment (decision 13)
```
- [ ] Draft MS-01 v2; owner and SME review. - [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] CHANGELOG (science), hashes, FS row, merge.

Risk: science. Model: Opus. Depends on: FS-20, FS-21, FS-22, and FS-06 for the retirement step.

## Phase E: the benchmark and the proof

### FS-25: Benchmark additions: answer sources barred, benchmark signatures, held-out per milestone

**Why:** without these the benchmark can see the answer, or tests a path production does not use (spec §6.8).

**Files:**
- Modify: `validation/benchmark/case_schema.py` (l.159). `Case` gains `answer_sources: tuple[Citation, ...]` and
  `milestone: str`.
- Modify: `validation_case.py` checks.
- Modify: the FS-04 runner. It bars answer sources from FS-19's lookup, runs in a benchmark tenant, and signs with a
  `benchmark` signature type that `sign_plan` refuses for production tenants.
- Test: `tests/validation/test_benchmark_barring.py`

**Done when:**
```python
def test_answer_source_barred_from_lookup(): ...
def test_benchmark_signature_refused_in_production(): ...
def test_milestone_held_out_unseen_until_final(): ...
def test_tagged_subset_selection(): ...              # a catalog PR touching "transporter" runs T101 + metformin
```
- [ ] Tests fail. - [ ] Implement. - [ ] Green. - [ ] `/code-review` + `/security-review` (signature type). - [ ] CHANGELOG, FS row, merge.

Risk: security. Model: Opus. Depends on: FS-04 (approved, waiting), FS-19, FS-20.

### FS-26: The OSP metformin model as a tier-1 case

**Why:** the first proof's case (decision 11). The snapshot has no PI blocks, so `osp_to_case` marks all 48 studies
`not_determinable`. Their roles must come from the published evaluation.

**Files:**
- Create: `docs/research/fitting-patterns/cases/T106-metformin-transporters/` (via `osp_to_case.convert`, l.306), with
  evidence roles from Hanke 2020 and the OSP evaluation report at commit 5586d01d.
- Create: `extraction/README.md`, with page and figure refs.

**Done when:**
- `validate(case_dir)` returns no problems;
- evidence roles cite their source;
- the owner picks the held-out studies (1 in 4) and approves the criteria, which are frozen by hash (`freeze`, l.145);
- a tier-0 re-run on the server on current `main` shows every pair identical, within 1e-3, or labelled.

- [ ] Extract roles. - [ ] Owner picks held-out and approves criteria. - [ ] Freeze. - [ ] Tier-0 re-run (owner's server step). - [ ] FS row, merge.

Risk: science. Model: Opus. Depends on: FS-25.

### FS-27: The core proof

**Why:** done for the core (spec §7).

**Steps (owner: server, budget, signatures):**
1. The FS-06 baseline (today's pipeline) over T101–T105 and T106.
2. The strategist (FS-10 to FS-25 merged) over the same cases. The held-out cases are opened last.
3. Project 1 as a product test through the web app on the server:
   - its plan is generated (the OSP structure first);
   - the owner signs it;
   - the runner reaches acceptance, or stops with one of the five classes, shown on the Run screen.
4. The report goes in `validation/benchmark/<date>-core/`.

**Done when:**
- T106 passes tier 0 and tier 1;
- the strategist beats the baseline on the core's cases;
- no case fails silently;
- every stop has a class and a named structure.

Otherwise the task is "not done", with every failing case listed.

Risk: normal (live evidence). Model: Opus. Depends on: FS-06, FS-21 to FS-26.

---

## Order and parallel work

```
FS-10 ── FS-11
FS-12 ──────────────────────────────┐
FS-13 ─┬─ FS-14 ─┬─ FS-16           │
       └─ FS-15 ─┘                  │
FS-17 ──────────────────────────────┤
FS-10 + FS-14 ── FS-18 ─┬─ FS-19    │
                        └─ FS-20 ───┴─ FS-21 ── FS-22 ── FS-24
FS-23 (any time)
FS-04 + FS-19 + FS-20 ── FS-25 ── FS-26 ── FS-27 (also FS-06, FS-21..FS-26)
```

These can run at the same time from the start (different files): FS-10, FS-12, FS-13, FS-17 and FS-23.

## What this plan leaves for later (the owner's order, decision 9)

The type-specific gaps get their own rows after the core proof, each closed the way spec §6.11 says (harvest, builder,
catalog entry, case), in this order:
1. DDI and pharmacogenomics (G8, G9);
2. renal (G3, G7, G12);
3. biliary (G2);
4. formulations and routes (G10, G11);
5. biologics (G1);
6. MoBi-only structures (G21).

The food path (G19) and specific binding (G13) join the gap their cases need.

## Proposed FS rows

FS-10 to FS-27, as above. The FS coordinator adds them to `docs/plans/FS_TRACKER.md` as `proposed` and writes the
briefs. None starts before the owner approves.
