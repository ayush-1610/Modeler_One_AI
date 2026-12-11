"""Activities for the campaign workflows (task T-13).

Most steps are wired to real subsystems: `plan_campaign` runs the S0 completeness gate from the CPF,
`build_round_snapshot` regenerates the stage snapshot from the CPF and the MAP's scenarios (T-16 +
`pbpk_domain.campaign.round_build`), `choose_action` picks the first permitted action (the deterministic
fallback the strategist agent in T-15 will refine), and `resume_campaign`/`record_round` read and write
durable, audited campaign state through the persistence layer (T-05) when `MODELER_DATABASE_URL` is set —
resuming past finished stages and appending each round, `evaluate_round` reduces the round's simulated
profiles to PK and judges them against the tier gate (`pbpk_domain.campaign.evaluate` over T-18 NCA +
`acceptance`), and `diagnose_round` maps the round's evidence to permitted actions with the deterministic
diagnostics ruleset (`pbpk_domain.diagnostics`, T-14). The round's snapshot is simulated on the engine: the
workflow schedules `run_engine_job` (task `simulate`) on the engine task queue with the job `prepare_round_job`
builds, and `run_round` finalizes the round by pointing the result at the engine's `profiles.json` (the bundle
`evaluate_round` reads) and applying any fit estimates into a new CPF version. On a fit round `build_round_snapshot`
also assembles the `FitRoundRequest` (parameters resolved to PK-Sim paths, PI spec built against the observed
profiles). On a fit round the simulate step also exports one pkml per simulation, `collect_pkml_inputs` turns
them into the fit's model inputs, and the fitting child runs; run_round then applies the winning estimates.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from urllib.parse import unquote, urlparse

from temporalio import activity

from modeler_contracts.runs import (
    ActionChoice,
    CampaignRequest,
    EngineInput,
    EngineJob,
    EngineManifest,
    FitParameterBounds,
    FitRoundRequest,
    ResumeState,
    RoundBuild,
    RoundContext,
    RoundDiagnosis,
    RoundEvaluation,
    RoundRecord,
    RoundRun,
    RoundRunResult,
    S0Readiness,
    StagePlan,
    StageRequest,
)
from modeler_contracts.runtime import runtime_env
from modeler_orchestrator.campaign_store import CampaignStore
from pbpk_domain.atomic_io import atomic_write_bytes

# The round simulates one built snapshot (a few small simulations) on the small engine class.
ROUND_RESOURCE_CLASS = "s"
# Canonical result the engine writes and evaluate_round reads: {"profiles": {study_id: {times_min, concentrations}}}.
ROUND_PROFILES_NAME = "profiles.json"
# The name the round's snapshot is given as an engine input. run_job.R's simulate task reads it by this name, and
# PK-Sim names every exported model after it: "<input stem>-<simulation>.pkml". The fit spec must reference
# exactly those names, or the parameter identification cannot find its models.
ROUND_SNAPSHOT_INPUT = "snapshot.json"


def exported_pkml_name(simulation: str) -> str:
    """The file name the engine exports a round simulation's model under (see ROUND_SNAPSHOT_INPUT)."""
    return f"{Path(ROUND_SNAPSHOT_INPUT).stem}-{simulation}.pkml"
# Fit-round sizing from the engine benchmark (osp-engine-facts): 0.506 s/simulation.
FIT_SECONDS_PER_SIM = 0.506
FIT_EVALUATIONS_PER_START = 40
# The plasma output every simulation selects (matches builder.PLASMA_OUTPUT_PATH).
PLASMA_OUTPUT_PATH = "Organism|PeripheralVenousBlood|{compound}|Plasma (Peripheral Venous Blood)"

_store: CampaignStore | None = None
_store_checked = False


def _campaign_store() -> CampaignStore | None:
    """The campaign store from MODELER_DATABASE_URL, created once; None when no database is configured."""
    global _store, _store_checked
    if not _store_checked:
        _store = CampaignStore.from_env()
        _store_checked = True
    return _store


def _local_path(uri: str) -> Path | None:
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return None
    return Path(unquote(parsed.path))


def _load_local_text(uri: str) -> str | None:
    """The text of a local ``file://`` document, or None when it is not a loadable local file.

    Callers treat None as "not available here" and degrade gracefully, so a missing file must not raise."""
    path = _local_path(uri)
    if path is None or not path.exists():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _load_local_json(uri: str) -> dict | None:
    """Parse a local `file://` JSON document, or None when it is not a loadable local file."""
    path = _local_path(uri)
    if path is None or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


@activity.defn(name="plan_campaign")
def plan_campaign(request: CampaignRequest) -> S0Readiness:
    """S0 readiness. Runs the CPF completeness gate (MS-01 §2.2) when the CPF is a local file; other
    object stores are read once T-07 lands."""
    text = _load_local_text(request.cpf_uri)
    if text is None:
        return S0Readiness(ready=True, findings=["CPF not loadable in this environment; completeness not checked (T-07 pending)"])
    from pbpk_domain.cpf import CPF

    cpf = CPF.model_validate_json(text)
    departures = _map_departures(request, cpf)
    system = _round_system(request, cpf)
    if system is not None:
        # every compound of the system is simulated, so each must be ready (MS-01 §2.2 per compound)
        outcomes = [(c.compound, plan_campaign_cpf(c)) for c in system.compounds]
        return S0Readiness(ready=all(r.ready for _n, r in outcomes),
                           findings=[*departures, *(f"{name}: {f}" for name, r in outcomes for f in r.findings)])
    readiness = plan_campaign_cpf(cpf)
    return S0Readiness(ready=readiness.ready, findings=[*departures, *readiness.findings]) if departures else readiness


def _map_departures(request: CampaignRequest, cpf) -> list[str]:
    """Where the CPF departs from the parameter table its MAP signed (D-36). Outside development the start refused
    such a run; a development run says so here."""
    map_text = _load_local_text(request.map_uri) if request.map_uri else None
    if map_text is None:
        return []
    from pbpk_domain.campaign.map import MapDocument, cpf_differences

    return [f"the CPF differs from its MAP (development run): {d}" for d in cpf_differences(MapDocument.model_validate_json(map_text), cpf)]


def plan_campaign_cpf(cpf) -> S0Readiness:
    """S0 readiness of one compound's CPF."""
    from pbpk_domain.cpf import check_completeness
    from pbpk_domain.cpf.build import missing_expression_profiles, unplaceable_parameters

    report = check_completeness(cpf)
    findings = list(report.missing)
    # A pathway the CPF names but the builder cannot place would be silently absent from every simulation.
    unplaced = unplaceable_parameters(cpf) if report.ready else ()
    for pid in unplaced:
        findings.append(f"{pid} cannot be placed in the model (no engine binding the builder supports): the "
                        "simulation would run without this pathway")
    # MS-01 §S0: every enzyme/transporter a process names must have an expression profile, or the process
    # silently eliminates nothing on the engine.
    for molecule in missing_expression_profiles(cpf):
        findings.append(f"no expression profile for {molecule}: its processes cannot act in PK-Sim "
                        "(harvest it from an OSP reference model into the expression library)")
    return S0Readiness(ready=report.ready and not unplaced and not missing_expression_profiles(cpf), findings=findings)


@activity.defn(name="plan_stage")
def plan_stage(request: StageRequest) -> StagePlan:
    """Decide what a stage does from the signed MAP before its first round (MS-01 §4).

    S1–S3 (and SM) are fit loops, S4/S5 simulate the final CPF once and judge it. A stage with no scenario is skipped
    with its documented reason (e.g. no oral study -> S2 skipped, decision tree §6.2; no external study -> S5
    not achievable) instead of running a round that has nothing to simulate and escalating on it. A stage the MAP
    does not plan at all (SM for a single compound, MS-01 v1.3 §6.5) is "absent": not part of this campaign."""
    from pbpk_domain.campaign.map import METABOLITE_STAGE, TRAINING_STAGES, VALIDATION_STAGES, MapDocument, stage_coverage

    kind = "validate" if request.stage in VALIDATION_STAGES else "fit" if request.stage in TRAINING_STAGES else "readiness"
    map_text = _load_local_text(request.map_uri) if request.map_uri else None
    if (request.stage == METABOLITE_STAGE and map_text is not None
            and all(p.stage != METABOLITE_STAGE for p in MapDocument.model_validate_json(map_text).stage_plan)):
        return StagePlan(stage=request.stage, kind="absent")
    if request.stage == "SJ":
        # the joint refinement (MS-01 v1.1, UNVERIFIED): every internal study of S1–S3 and SM; what it refits is
        # decided from the CPF when it runs (the parameters those stages fitted)
        if map_text is None:
            return StagePlan(stage="SJ", kind="joint", notes=["MAP not locally loadable; stage not pre-planned"])
        doc = MapDocument.model_validate_json(map_text)
        studies = sorted({s.study_id for s in doc.scenarios if s.stage in TRAINING_STAGES})
        return StagePlan(stage="SJ", kind="joint", studies=studies,
                         skip_reason=None if studies else "No internal study: there is nothing to refine jointly.")
    if map_text is None:
        # Without a loadable MAP the stage cannot be planned here; run it and let the round report why.
        return StagePlan(stage=request.stage, kind=kind, notes=["MAP not locally loadable; stage not pre-planned"])
    coverage = stage_coverage(MapDocument.model_validate_json(map_text), request.stage)
    return StagePlan(stage=request.stage, kind=coverage.kind, studies=list(coverage.studies),
                     skip_reason=coverage.skip_reason, notes=list(coverage.notes))


def _round_system(ctx, cpf):
    """The round's model system with the parent's current (possibly fitted) CPF, or None for one compound: the system
    beside the round's CPF when a fit moved another compound, else the campaign's (`round_system`)."""
    from modeler_orchestrator.round_system import round_system

    return round_system(ctx.cpf_uri, getattr(ctx, "system_uri", ""), cpf)


def _round_stem(ctx: RoundContext) -> str:
    """The round's artifact name; a post-fit re-simulation gets its own, so it never overwrites the main pass."""
    return (f"{ctx.campaign_id}-{ctx.stage}-r{ctx.round_index}" + (f"-{ctx.phase}" if ctx.phase else "")
            + (f"-c{ctx.cycle}" if ctx.cycle > 1 else ""))


@activity.defn(name="resume_campaign")
async def resume_campaign(request: CampaignRequest) -> ResumeState:
    """Reconstruct progress from persisted rows (create the campaign row on first run) so a re-started
    campaign resumes past the stages it already finished. Without a database, every campaign starts fresh."""
    store = _campaign_store()
    if store is None:
        return ResumeState(last_completed_stage=None, cpf_uri=request.cpf_uri, cpf_sha256=request.cpf_sha256)
    return await store.resume(request)


FIT_OPS = ("fit", "fix_and_refit")


def _stage_fits(ctx: RoundContext, cpf, map_doc, system=None) -> tuple[tuple[str, ...], tuple, str | None]:
    """What the pending action fits, the parameters MS-01's fix_and_refit fixed so far in the stage (in order), and why a
    fix could not be decided, if so. The stage's actions are replayed (``actions_tried``, ending with the pending one):
    a fit names its parameters, less any fixed earlier in the stage; a fix_and_refit fixes the more reliable of its pair
    at the signed source value (`pbpk_domain.identifiability`) and refits the previous fit's other parameters (PI-2b)."""
    from pbpk_domain.fit_spec import resolve_fit_ids
    from pbpk_domain.identifiability import choose_fixed

    actions = list(ctx.actions_tried)
    if ctx.pending_action and (not actions or actions[-1] != ctx.pending_action):
        actions.append(ctx.pending_action)  # the joint refinement's fit is not in a round loop's actions
    signed = {p.id: p for p in map_doc.cpf_parameters}
    fit_ids: tuple[str, ...] = ()
    fixed: list = []
    for action in actions:
        op, _, target = action.partition(" ")
        if op == "fit":
            held = {f.fixed for f in fixed}
            fit_ids = tuple(cid for cid in dict.fromkeys(c for part in target.split("+") for c in resolve_fit_ids(cpf, part, system))
                            if cid not in held)
        elif op == "fix_and_refit":
            a, _, b = target.partition("|")
            choice = choose_fixed(a, b, signed)
            if isinstance(choice, str):
                return (), tuple(fixed), f"non-identifiable pair {a} and {b}: {choice}"
            fixed.append(choice)
            fit_ids = tuple(cid for cid in fit_ids if cid != choice.fixed)
    return fit_ids, tuple(fixed), None


def _fix_note(ctx: RoundContext, choice) -> str:
    unit = f" {choice.unit}" if choice.unit else ""
    return (f"MS-01 fix_and_refit at {ctx.stage} round {ctx.round_index}: {choice.fixed} fixed at its signed source value "
            f"{choice.value:g}{unit}, {choice.refit} refitted; {choice.reason}")


def _round_base(ctx: RoundContext) -> tuple[str, str, str | None]:
    """The CPF the round works on, and why a fix was not applied: ctx's CPF, or, when the pending action is MS-01's
    fix_and_refit, a new version with the more reliable parameter of the pair back at its signed source value. It is
    written beside the CPF under the same name each time (the build and the fit both read it), and it carries forward
    even when the refit produces no estimate."""
    if not ctx.pending_action or not ctx.pending_action.startswith("fix_and_refit ") or not ctx.map_uri:
        return ctx.cpf_uri, ctx.cpf_sha256, None
    cpf_text, map_text = _load_local_text(ctx.cpf_uri), _load_local_text(ctx.map_uri)
    if cpf_text is None or map_text is None:
        return ctx.cpf_uri, ctx.cpf_sha256, "the CPF or the MAP is not locally loadable"

    from pbpk_domain.campaign.map import MapDocument
    from pbpk_domain.cpf import CPF
    from pbpk_domain.identifiability import fix_at_source

    cpf = CPF.model_validate_json(cpf_text)
    _ids, fixed, problem = _stage_fits(ctx, cpf, MapDocument.model_validate_json(map_text), _round_system(ctx, cpf))
    if problem or not fixed:
        return ctx.cpf_uri, ctx.cpf_sha256, problem or "no pair to fix"  # the diagnosis escalates such a pair first
    try:
        updated = fix_at_source(cpf, fixed[-1], note=_fix_note(ctx, fixed[-1]))
    except ValueError as exc:
        activity.logger.warning("fix_and_refit %s %s round %d: not applied (%s)", ctx.campaign_id, ctx.stage, ctx.round_index, exc)
        return ctx.cpf_uri, ctx.cpf_sha256, str(exc)
    payload = updated.model_dump_json().encode("utf-8")
    out = _local_path(ctx.cpf_uri).parent / "cpf" / f"{_round_stem(ctx)}-fixed.json"
    atomic_write_bytes(out, payload)
    system = _round_system(ctx, cpf)
    if system is not None:
        from modeler_orchestrator.round_system import write_beside
        from pbpk_domain.system import with_cpf

        write_beside(out, with_cpf(system, updated))
    return out.as_uri(), hashlib.sha256(payload).hexdigest(), None


def _build_fit_request(ctx: RoundContext, cpf, map_doc, *, snapshot_stem: str, out_dir: Path,
                       system=None, why: list[str] | None = None,
                       fit_ids: tuple[str, ...] | None = None) -> FitRoundRequest | None:
    """Assemble the round's FitRoundRequest from the chosen action, the CPF and the observed profiles.

    Returns None (the round then simulates instead of fitting) when there is no fittable parameter, no
    observed profile to fit against, or the spec cannot be built; the reason is appended to ``why``, so the round's
    notes say why no parameter identification ran. ``fit_ids`` are the parameters the stage's actions leave to fit
    (`_stage_fits`); without them the target is resolved here. The pkml model inputs are left empty here and filled by
    the snapshot->pkml conversion step before the fit runs."""
    why = why if why is not None else []
    from pbpk_domain.campaign.round_build import protocol_name, scenario_alternatives, scenarios_for_stage
    from pbpk_domain.cpf.build import ALTERNATIVE_GROUP_OF_ID
    from pbpk_domain.cpf.formulations import FormulationError, resolve_formulation_name
    from pbpk_domain.fit_spec import FitSimulation, FitSpecError, build_fit_spec, pi_observed, resolve_fit_ids
    from pbpk_domain.system import analyte_molecular_weight
    from pbpk_domain.units import is_molar

    target = ctx.pending_action.split(" ", 1)[1] if ctx.pending_action and " " in ctx.pending_action else ""
    # a joint fit names several parameters, "a+b+c" (SJ); a single target resolves as before. In a model system a
    # target may name another compound's parameter, "<compound>::<id>" (multi-compound phase 2, D-25)
    fit_ids = list(fit_ids if fit_ids is not None else
                   dict.fromkeys(cid for part in target.split("+") for cid in resolve_fit_ids(cpf, part, system)))
    if not fit_ids:
        activity.logger.info("build_round_snapshot %s %s: no fittable CPF parameter for %r", ctx.campaign_id, ctx.stage, target)
        why.append(f"no parameter left to refit after {target!r}" if ctx.pending_action.startswith("fix_and_refit ")
                   else f"no fittable CPF parameter for {target!r}")
        return None

    # The strategist's bounds are keyed by the (possibly templated) action target; apply them to every
    # concrete parameter that target resolves to. Absent an override, build_fit_spec uses the CPF's policy.
    pending = ctx.pending_bounds_override or {}
    override: dict[str, tuple[float, float]] = {}
    for cid in fit_ids:
        bounds = pending.get(cid) or pending.get(target)
        if bounds and len(bounds) == 2:
            override[cid] = (float(bounds[0]), float(bounds[1]))

    observed_doc = _load_local_json(ctx.observed_uri) if ctx.observed_uri else {}
    mw = cpf.get("phys.mw")
    mol_weight = mw.numeric_value if mw is not None else None
    output_path = PLASMA_OUTPUT_PATH.format(compound=cpf.compound)
    simulations = []
    for scenario in scenarios_for_stage(map_doc.scenarios, ctx.stage):
        if not scenario.gated:
            continue  # a model system's metabolite / sum study is reported, not fitted (phase 1)
        # a simulation selecting another alternative of a fitted value's group (Itraconazole capsule fed solubility)
        # does not use that value: setting it there would overwrite the alternative, so the study is left out
        other = {ALTERNATIVE_GROUP_OF_ID[c] for c in fit_ids if c in ALTERNATIVE_GROUP_OF_ID} & set(scenario_alternatives(cpf, scenario))
        if other:
            activity.logger.info("build_round_snapshot %s %s: %s left out of the fit of %s (it selects another %s alternative)",
                                 ctx.campaign_id, ctx.stage, scenario.study_id, ", ".join(fit_ids), ", ".join(sorted(other)))
            continue
        profile = (observed_doc or {}).get(scenario.study_id, {}).get("profile")
        # the observed values convert with the molecular weight of what the study measures: in a model system its
        # analyte's (a metabolite's own, or a molar sum's shared one); a sum with no single weight is not fitted
        study_weight = mol_weight
        if system is not None and scenario.analyte:
            study_weight, skipped = analyte_molecular_weight(system, scenario.analyte)
            if skipped:
                activity.logger.info("build_round_snapshot %s %s: %s left out of the fit (%s)",
                                     ctx.campaign_id, ctx.stage, scenario.study_id, skipped)
                continue
        if not profile or study_weight is None:
            continue
        # Observed profiles are stored in the engine's units (µmol/l, `pbpk_domain.units`); declare the molar
        # dimension, or ospsuite reads µmol/l as a mass concentration and the fit is meaningless or fails.
        dimension = "Concentration (molar)" if is_molar(profile["unit"]) else "Concentration (mass)"
        formulation = None
        if scenario.route == "oral" and scenario.formulation not in ("solution", "suspension"):
            try:
                formulation, _ = resolve_formulation_name(cpf, scenario.formulation_name)
            except FormulationError:
                formulation = None
        simulations.append(FitSimulation(
            study_id=scenario.study_id, pkml=exported_pkml_name(scenario.study_id),
            output_path=scenario.analyte_output or output_path,
            # the SD's PK-Sim error type as the profile names it (profile_landing took it from pbpk_domain.spread);
            # absent for an arithmetic SD, so today's spec bytes do not change
            observed=pi_observed(scenario.study_id, profile["times"], profile["values"], time_unit=profile["time_unit"],
                                 unit=profile["unit"], mol_weight=study_weight, dimension=dimension,
                                 sd=profile.get("sd"), lloq=profile.get("lloq"), error_type=profile.get("sd_type")),
            protocol=protocol_name(scenario.study_id), formulation=formulation,
        ))
    if not simulations:
        activity.logger.info("build_round_snapshot %s %s: no observed profile to fit against", ctx.campaign_id, ctx.stage)
        why.append(f"no observed profile of a {ctx.stage} study to fit {', '.join(fit_ids)} against")
        return None

    try:
        # the joint refinement weighs every study equally (MS-01 v1.1 SJ, D-04); a stage fit weighs every point
        spec = build_fit_spec(cpf, fit_ids, simulations, bounds_override=override or None, seed=ctx.seed,
                              equal_study_weights=ctx.stage == "SJ", system=system)
    except FitSpecError as exc:
        activity.logger.info("build_round_snapshot %s %s: fit spec not built (%s)", ctx.campaign_id, ctx.stage, exc)
        why.append(f"the fit of {', '.join(fit_ids)} could not be specified: {exc}")
        return None

    spec_path = out_dir / f"{snapshot_stem}-pi_spec.json"
    payload = json.dumps(spec, ensure_ascii=False, indent=2).encode("utf-8")
    atomic_write_bytes(spec_path, payload)
    # the multi-start draws what the engine optimises, on the scale the spec gives it (the signed fit policy's,
    # fit_spec): each parameter outside a group, and each group's factor (PI-4 B2) in place of its members
    bounds = [FitParameterBounds(name=p["name"], lower=p["min"], upper=p["max"], log_scale=p.get("scale") == "log")
              for p in [*(p for p in spec["parameters"] if not p.get("group")), *spec.get("groups", [])]]
    activity.logger.info("build_round_snapshot %s %s round %d: fit request for %s over %d study(ies)",
                         ctx.campaign_id, ctx.stage, ctx.round_index, ",".join(fit_ids), len(simulations))
    return FitRoundRequest(
        round_id=f"{ctx.campaign_id}-{ctx.stage}-r{ctx.round_index}", tenant_id=ctx.tenant_id,
        base_spec_uri=spec_path.as_uri(), base_spec_sha256=hashlib.sha256(payload).hexdigest(),
        parameters=bounds, simulations_per_evaluation=len(simulations), evaluations_per_start=FIT_EVALUATIONS_PER_START,
        seconds_per_simulation=FIT_SECONDS_PER_SIM, cores=int(runtime_env().get("engine_cores", "48")),
        budget_seconds=int(max(60.0, ctx.deadline_seconds)) if ctx.deadline_seconds else 3600, seed=ctx.seed, model_inputs=[],
    )


@activity.defn(name="collect_pkml_inputs")
def collect_pkml_inputs(manifest: EngineManifest) -> list[EngineInput]:
    """The per-simulation pkml the engine exported (``snapshot-<Sim>.pkml``, `exported_pkml_name`), as the fit's
    model inputs.

    The simulate step runs with ``export_pkml`` on a fit round, so its manifest carries one pkml per
    simulation; each becomes an EngineInput named by its bare file name (which matches the pkml names the PI
    spec's `simulations[].pkml` reference). Empty when the engine produced no pkml, so the fit is skipped."""
    return [
        EngineInput(name=Path(o.name).name, uri=o.uri, sha256=o.sha256)
        for o in manifest.outputs if o.name.endswith(".pkml")
    ]


@activity.defn(name="build_round_snapshot")
def build_round_snapshot(ctx: RoundContext) -> RoundBuild:
    """Regenerate the round's snapshot from the CPF and the MAP's scenarios for this stage.

    Loads the CPF and MAP (local `file://` today; the object store lands with the run wiring), builds the
    stage snapshot via `pbpk_domain.campaign.round_build.build_stage_snapshot`, writes it next to the CPF and
    returns its URI and content hash. When the pending action is a fit, it also assembles the round's
    FitRoundRequest (`_build_fit_request`: resolve the parameters, build the PI spec against the observed
    profiles, persist it) — None when nothing is fittable, so the round simulates instead. MS-01's fix_and_refit
    builds from the CPF with the pair's more reliable parameter fixed at its signed source value (`_round_base`) and
    fits the rest. When the CPF or MAP is not locally loadable, or no scenario trains this stage (e.g. the validation
    stages), the round falls back to echoing the CPF so the workflow still advances; the reason is logged."""
    needs_fit = bool(ctx.pending_action and ctx.pending_action.split(" ", 1)[0] in FIT_OPS)

    def _echo(reason: str) -> RoundBuild:
        activity.logger.info(
            "build_round_snapshot %s %s round %d: echoing CPF (%s)", ctx.campaign_id, ctx.stage, ctx.round_index, reason
        )
        return RoundBuild(snapshot_uri=ctx.cpf_uri, snapshot_sha256=ctx.cpf_sha256, needs_fit=needs_fit, fit_request=None)

    base_uri, _base_sha, not_fixed = _round_base(ctx)
    cpf_text = _load_local_text(base_uri)
    map_text = _load_local_text(ctx.map_uri) if ctx.map_uri else None
    if cpf_text is None or map_text is None:
        return _echo("CPF or MAP not locally loadable (object-store I/O pending)")

    from pbpk_domain.campaign.map import VALIDATION_STAGES, MapDocument
    from pbpk_domain.campaign.round_build import ScenarioBuildError, build_stage_snapshot
    from pbpk_domain.cpf import CPF

    cpf = CPF.model_validate_json(cpf_text)
    map_doc = MapDocument.model_validate_json(map_text)
    system = _round_system(ctx, cpf)
    try:
        # A validation stage judges every study it can build and names the rest; a fitting stage must not
        # silently fit to fewer studies than the MAP planned, so it fails on any unbuildable one.
        # S6 predicts from the internal studies (S4's scenarios) with the final CPF.
        scenario_stage = "S4" if ctx.stage == "S6" else ctx.stage
        stage = build_stage_snapshot(cpf, list(map_doc.scenarios), stage=scenario_stage, seed=ctx.seed,
                                     skip_unbuildable=scenario_stage in VALIDATION_STAGES, system=system)
    except ScenarioBuildError as exc:
        echoed = _echo(str(exc))
        echoed.notes = [str(exc)]
        return echoed

    out = _local_path(ctx.cpf_uri).parent / "snapshots" / f"{_round_stem(ctx)}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    stage.snapshot.dump(out)
    # The hash the engine job carries must be of the exact file bytes the engine downloads (dump() writes the
    # pretty PK-Sim form), not the canonical content hash — otherwise the runner's integrity check rejects it.
    snapshot_sha = hashlib.sha256(out.read_bytes()).hexdigest()
    for note in stage.notes:
        activity.logger.info("build_round_snapshot %s %s: %s", ctx.campaign_id, ctx.stage, note)
    why: list[str] = []
    fixes: list[str] = []
    fit_request = None
    if needs_fit:
        fit_ids, fixed, problem = _stage_fits(ctx, cpf, map_doc, system)
        if problem or not_fixed:
            why.append(problem or f"the parameter to fix could not be set to its signed source value ({not_fixed})")
        else:
            if ctx.pending_action.startswith("fix_and_refit "):
                fixes.append(_fix_note(ctx, fixed[-1]))
            fit_request = _build_fit_request(ctx, cpf, map_doc, snapshot_stem=out.stem, out_dir=out.parent, system=system,
                                             why=why, fit_ids=fit_ids)
    activity.logger.info(
        "build_round_snapshot %s %s round %d: built %d simulation(s) fit=%s fit_request=%s",
        ctx.campaign_id, ctx.stage, ctx.round_index, len(stage.simulations), needs_fit, fit_request is not None,
    )
    return RoundBuild(
        snapshot_uri=out.as_uri(), snapshot_sha256=snapshot_sha, needs_fit=needs_fit, fit_request=fit_request,
        notes=[*stage.notes, *fixes, *(f"FIT NOT RUN in round {ctx.round_index} ({ctx.pending_action}): {w}" for w in why)],
    )


# The values PK-Sim calculates when it builds the model and the platform shows (T34, T3-S17), read back by the engine
# (run_job.R `read_parameters` -> parameters.json): today the intestinal permeability PK-Sim calculates from
# lipophilicity and molecular weight when the CPF gives none (a DERIVED record with no value, T1a).
READ_BACK_IDS = ("perm.intestinal",)
PARAMETERS_NAME = "parameters.json"
# what PK-Sim calculates it from (`modeler_project.inputs.CALCULATED_PERMEABILITY`): kept with the value, so a page can
# tell a value calculated from other inputs than the current ones
READ_BACK_BASIS = ("phys.logp", "phys.mw")


def read_back_parameters(cpf_uri: str) -> list[dict]:
    """The engine's `read_parameters` for this CPF: each calculated value (DERIVED, no value of ours) by its harvested
    PK-Sim path in the simulation and the CPF's unit, with its CPF id and the CPF's values it is calculated from (`basis`).
    Empty when the CPF is not loadable or gives every value; a parameter with no harvested path is never asked for
    (`pksim_parameter_path` raises)."""
    cpf_text = _load_local_text(cpf_uri) if cpf_uri else None
    if not cpf_text:
        return []
    from pbpk_domain.cpf import CPF, ParameterStatus
    from pbpk_domain.pksim_paths import ParameterPathError, pksim_parameter_path

    cpf = CPF.model_validate_json(cpf_text)
    asked = []
    for cpf_id in READ_BACK_IDS:
        record = cpf.get(cpf_id)
        if record is None or record.status is not ParameterStatus.DERIVED or record.value is not None:
            continue
        try:
            path = pksim_parameter_path(record, compound=cpf.compound)
        except ParameterPathError:
            continue
        basis = {b: r.value for b in READ_BACK_BASIS if (r := cpf.get(b)) is not None}
        asked.append({"cpf_id": cpf_id, "path": path, "unit": record.unit or "", "basis": basis})
    return asked


def read_back_values(manifest: EngineManifest | None, asked: list[dict]) -> dict[str, dict]:
    """PK-Sim's values the engine read back (`parameters.json`), by CPF id: {value, unit, simulations: {name: value}}
    with `value` the one every simulation gives (None when they differ), and `missing`: the simulations without it.
    Nothing is computed here: every number is the engine's."""
    if manifest is None or manifest.status != "SUCCEEDED" or not asked:
        return {}
    output = next((o for o in manifest.outputs if Path(o.name).name == PARAMETERS_NAME), None)
    read = _load_local_json(output.uri) if output is not None else None
    if not read:
        return {}
    values: dict[str, dict] = {}
    for a in asked:
        by_sim = {sim: v[a["path"]] for sim, v in sorted(read.items()) if isinstance(v, dict) and a["path"] in v}
        numbers = {sim: x for sim, v in by_sim.items() if isinstance(x := v.get("value"), int | float) and not isinstance(x, bool)
                   and math.isfinite(x)}
        if not numbers:
            continue
        units = {v["unit"] for v in by_sim.values()}
        values[a["cpf_id"]] = {
            "value": next(iter(numbers.values())) if len(set(numbers.values())) == 1 else None,
            "unit": units.pop() if len(units) == 1 else None,
            "simulations": numbers, "path": a["path"], "basis": a.get("basis", {}),
            "missing": sorted(sim for sim, v in read.items() if not isinstance(v, dict) or sim not in numbers),
        }
    return values


@activity.defn(name="prepare_round_job")
def prepare_round_job(ctx: RoundContext, build: RoundBuild) -> EngineJob:
    """Build the engine job that simulates the round's snapshot. The engine writes the canonical profile
    bundle (`profiles.json`) plus the raw OSP CSVs under the job's outputs prefix. On a fit round it also
    exports one pkml per simulation (`export_pkml`) — the per-simulation model the parameter identification
    fits — which `collect_pkml_inputs` turns into the fit's model inputs."""
    root = runtime_env().object_store_root()
    round_dir = f"r{ctx.round_index}" + (f"-{ctx.phase}" if ctx.phase else "")
    return EngineJob(
        job_id=_round_stem(ctx),
        tenant_id=ctx.tenant_id,
        task="simulate",
        inputs=[EngineInput(name=ROUND_SNAPSHOT_INPUT, uri=build.snapshot_uri, sha256=build.snapshot_sha256)],
        outputs_uri=f"{root}/tenants/{ctx.tenant_id}/campaigns/{ctx.campaign_id}/{ctx.stage}/{round_dir}",
        # pkml per simulation: the fit's models on a fit round, and the VPC's models on a stage the VPC gates; and the
        # values PK-Sim calculates, read back from the model it built (T34)
        options={**({"export_pkml": True} if ((build.needs_fit and build.fit_request is not None) or _vpc_stage(ctx.stage)
                                              or ctx.stage == "S6") else {}),
                 **({"read_parameters": [{"path": a["path"], "unit": a["unit"]} for a in asked]}
                    if (asked := read_back_parameters(ctx.cpf_uri)) else {})},
        timeout_s=int(max(60.0, ctx.deadline_seconds)) if ctx.deadline_seconds else 600,
    )


def _vpc_stage(stage: str) -> bool:
    from pbpk_domain.campaign.vpc import VPC_STAGES

    return stage in VPC_STAGES


@activity.defn(name="prepare_vpc_jobs")
def prepare_vpc_jobs(ctx: RoundContext, manifest: EngineManifest) -> list[EngineJob]:
    """One population job per study the round simulated (MS-01 VPC): the study's exported model run across 100
    virtual individuals from its demographics, seed recorded, returning the 5/50/95 % band (``vpc.json``)."""
    from pbpk_domain.campaign.map import MapDocument
    from pbpk_domain.campaign.round_build import scenarios_for_stage
    from pbpk_domain.campaign.vpc import VPC_INDIVIDUALS, VPC_PERCENTILES, population_females

    map_text = _load_local_text(ctx.map_uri) if ctx.map_uri else None
    if map_text is None or manifest is None:
        return []
    map_doc = MapDocument.model_validate_json(map_text)
    pkml = {Path(o.name).name: o for o in manifest.outputs if o.name.endswith(".pkml")}
    cpf_text = _load_local_text(ctx.cpf_uri)
    compound = json.loads(cpf_text)["compound"] if cpf_text else ""
    root = runtime_env().object_store_root()
    jobs = []
    for scenario in scenarios_for_stage(map_doc.scenarios, ctx.stage):
        model = pkml.get(exported_pkml_name(scenario.study_id))
        if model is None or not scenario.gated:
            continue
        jobs.append(EngineJob(
            job_id=f"{_round_stem(ctx)}-vpc-{scenario.study_id}", tenant_id=ctx.tenant_id, task="population",
            inputs=[EngineInput(name="simulation.pkml", uri=model.uri, sha256=model.sha256)],
            outputs_uri=f"{root}/tenants/{ctx.tenant_id}/campaigns/{ctx.campaign_id}/{ctx.stage}/"
                        f"r{ctx.round_index}{'-' + ctx.phase if ctx.phase else ''}/vpc/{scenario.study_id}",
            options={
                "population": {
                    "population": scenario.population, "number_of_individuals": VPC_INDIVIDUALS,
                    "proportion_of_females": population_females(scenario),
                    "age_min": scenario.vpc_age_min, "age_max": scenario.vpc_age_max,
                },
                "seed": ctx.seed,
                "vpc": {"output_path": scenario.analyte_output or PLASMA_OUTPUT_PATH.format(compound=compound),
                        "percentiles": list(VPC_PERCENTILES)},
            },
            timeout_s=int(max(120.0, ctx.deadline_seconds)) if ctx.deadline_seconds else 900,
        ))
    return jobs


@activity.defn(name="evaluate_vpc")
def evaluate_vpc(ctx: RoundContext, evaluation: RoundEvaluation, manifests: list[EngineManifest]) -> RoundEvaluation:
    """Add the VPC to a round's evaluation: coverage of each study's observed points by its 5–95 % band; the gate
    needs every study at ≥ 80 % (MS-01 S1/S2). Metrics gain ``vpc`` per study; a failing study is a finding."""
    from pbpk_domain.campaign.vpc import VPC_GATE_STAGES, VPC_MIN_COVERAGE, coverage

    gating = ctx.stage in VPC_GATE_STAGES

    observed_doc = _load_local_json(ctx.observed_uri) if ctx.observed_uri else {}
    results: dict[str, dict] = {}
    findings = list(evaluation.findings)
    for manifest in manifests:
        band_file = next((o for o in manifest.outputs if Path(o.name).name == "vpc.json"), None)
        study_id = manifest.job_id.rsplit("-vpc-", 1)[-1]
        band = _load_local_json(band_file.uri) if band_file else None
        profile = ((observed_doc or {}).get(study_id) or {}).get("profile")
        if not band or not profile:
            findings.append(f"{study_id}: VPC not available ({'no band' if not band else 'no observed profile'})")
            results[study_id] = {"coverage": None, "passes": False}
            continue
        factor = minutes_per_unit(profile.get("time_unit", "min"))
        cov = coverage(study_id, band, [t * factor for t in profile["times"]], profile["values"], lloq=profile.get("lloq"))
        results[study_id] = {"coverage": round(cov.fraction, 3), "points": cov.n_points, "inside": cov.n_inside,
                             "individuals": cov.individuals, "passes": cov.passes,
                             "band": {"times_min": band["times_min"], "p5": band["percentiles"]["5"],
                                      "p50": band["percentiles"]["50"], "p95": band["percentiles"]["95"]}}
        if not cov.passes:
            flag = "" if gating else f" — reported, not gated at {ctx.stage} (MS-01 §4)"
            findings.append(f"{study_id} VPC: {cov.n_inside}/{cov.n_points} observed points inside the 5–95 % band "
                            f"({cov.fraction:.0%}, gate ≥ {VPC_MIN_COVERAGE:.0%}){flag}")
    vpc_ok = (bool(results) and all(r["passes"] for r in results.values())) or not gating
    metrics = dict(evaluation.metrics) | {"vpc": results}
    return RoundEvaluation(gate_passed=evaluation.gate_passed and vpc_ok, acceptable=evaluation.acceptable and vpc_ok,
                           metrics=metrics, findings=findings)


def minutes_per_unit(unit: str) -> float:
    from pbpk_domain.units import minutes_per

    return minutes_per(unit)


def _best_estimates(fit_outcome) -> dict[str, float]:
    """The winning start's parameter estimates, or {} when the fit produced none."""
    if fit_outcome is None or fit_outcome.best_start_index is None:
        return {}
    best = next((s for s in fit_outcome.starts if s.start_index == fit_outcome.best_start_index), None)
    return dict(best.estimates) if best and best.estimates else {}


def _apply_round_fit(ctx: RoundContext, fit_outcome) -> tuple[str, str]:
    """Transfer a fit's estimates into a new CPF version written next to the CPF; returns (cpf_uri, sha256).

    In a model system, an estimate for another compound (``<compound>::<id>``) goes into that compound's CPF, and the
    system as of the new version is written beside it (`round_system`); the new version's note names each compound
    it moved, with its version and content hash. Falls back to the unchanged CPF when no estimates were produced, the
    CPF is not locally loadable, or an estimate names a compound the system does not have."""
    base_uri, base_sha, _not_fixed = _round_base(ctx)  # MS-01 fix_and_refit: the fixed CPF, kept with or without estimates
    estimates = _best_estimates(fit_outcome)
    cpf_text = _load_local_text(base_uri) if estimates else None
    if not estimates or cpf_text is None:
        return base_uri, base_sha

    from modeler_orchestrator.round_system import moved_note, write_beside
    from pbpk_domain.cpf import CPF
    from pbpk_domain.fit_spec import FitSpecError, apply_fit_estimates, by_compound
    from pbpk_domain.system import with_cpf

    cpf = CPF.model_validate_json(cpf_text)
    system = _round_system(ctx, cpf)
    run = f"{ctx.campaign_id}-{ctx.stage}-r{ctx.round_index}" + (f"-c{ctx.cycle}" if ctx.cycle > 1 else "")
    try:
        best = next(s for s in fit_outcome.starts if s.start_index == fit_outcome.best_start_index)
        values = by_compound(estimates, cpf.compound)
        spreads = by_compound(getattr(best, "uncertainty", None) or {}, cpf.compound)
        own = values.pop(cpf.compound, {})
        moved = []
        for compound, theirs in values.items():
            if system is None or compound not in system.roles:
                raise FitSpecError(f"an estimate for {compound!r}, which is not a compound of this campaign's model system")
            other = apply_fit_estimates(system.cpf(compound), theirs, stage=ctx.stage, run=run,
                                        uncertainty=spreads.get(compound))
            system = with_cpf(system, other)
            moved.append(other)
        note = (f"applied {len(estimates)} fitted estimate(s) at {ctx.stage}; moved {moved_note(moved)} in the model "
                "system beside this CPF") if moved else None
        updated = (apply_fit_estimates(cpf, own, stage=ctx.stage, run=run, uncertainty=spreads.get(cpf.compound), note=note)
                   if own else cpf.replace(note=note))
    except FitSpecError as exc:
        activity.logger.warning("run_round %s %s round %d: fit not applied (%s)", ctx.campaign_id, ctx.stage, ctx.round_index, exc)
        return base_uri, base_sha

    payload = updated.model_dump_json().encode("utf-8")
    cycle = f"-c{ctx.cycle}" if ctx.cycle > 1 else ""
    out = _local_path(ctx.cpf_uri).parent / "cpf" / f"{ctx.campaign_id}-{ctx.stage}-r{ctx.round_index}{cycle}.json"
    atomic_write_bytes(out, payload)
    if system is not None:
        write_beside(out, with_cpf(system, updated))
    activity.logger.info(
        "run_round %s %s round %d: applied %d estimate(s) -> CPF v%d",
        ctx.campaign_id, ctx.stage, ctx.round_index, len(estimates), updated.version,
    )
    return out.as_uri(), hashlib.sha256(payload).hexdigest()


@activity.defn(name="run_round")
def run_round(run: RoundRun) -> RoundRunResult:
    """Finalize the round: apply any fit estimates into a new CPF version, and point the result at the
    engine's `profiles.json` (what `evaluate_round` reads).

    When the round fitted parameters, the winning start's estimates are transferred into a new CPF version
    (status FITTED) carried forward to the next round. When the engine step was skipped (no snapshot was
    built for this stage) or produced no profile bundle, the result points at a marker URI so evaluate
    reports it has nothing to judge rather than a false pass."""
    ctx = run.context
    cpf_uri, cpf_sha = _apply_round_fit(ctx, run.fit_outcome)

    manifest = run.manifest
    if manifest is not None and manifest.status == "SUCCEEDED":
        for output in manifest.outputs:
            if Path(output.name).name == ROUND_PROFILES_NAME:
                activity.logger.info(
                    "run_round %s %s round %d: profiles at %s", ctx.campaign_id, ctx.stage, ctx.round_index, output.uri
                )
                return RoundRunResult(results_uri=output.uri, cpf_uri=cpf_uri, cpf_sha256=cpf_sha)
        activity.logger.warning(
            "run_round %s %s round %d: engine manifest has no %s output", ctx.campaign_id, ctx.stage, ctx.round_index, ROUND_PROFILES_NAME
        )
    return RoundRunResult(results_uri=f"{ctx.cpf_uri}#no-results-r{ctx.round_index}", cpf_uri=cpf_uri, cpf_sha256=cpf_sha)


@activity.defn(name="evaluate_round")
def evaluate_round(ctx: RoundContext, run_result: RoundRunResult) -> RoundEvaluation:
    """Reduce the round's simulated profiles to PK and judge them against the tier gate.

    Reads the MAP (tier + each study's fitting/validation role), the run's normalized profile bundle
    (``results_uri`` -> ``{"profiles": {study_id: {"times_min", "concentrations"}}}``, written by `run_round`
    once the engine is wired) and the observed PK (``ctx.observed_uri`` -> ``{study_id: {"auc", "cmax"}}``),
    then calls `pbpk_domain.campaign.evaluate.assess_round`. When the MAP, results or observed PK are not yet
    available, no gate can pass, so the round proceeds to diagnostics rather than falsely passing; the reason
    is recorded in the findings."""

    def _cannot(reason: str) -> RoundEvaluation:
        return RoundEvaluation(gate_passed=False, acceptable=False, metrics={}, findings=[reason])

    map_text = _load_local_text(ctx.map_uri) if ctx.map_uri else None
    if map_text is None:
        return _cannot("evaluation: MAP not locally loadable (object-store I/O pending)")
    profiles_doc = _load_local_json(run_result.results_uri)
    if not profiles_doc or "profiles" not in profiles_doc:
        return _cannot("evaluation: no simulated profile bundle from the run yet (run_round/engine pending)")

    from pbpk_domain.campaign.evaluate import ObservedPK, SimulatedProfile, acceptance_role, assess_round
    from pbpk_domain.campaign.map import MapDocument
    from pbpk_domain.units import minutes_per

    map_doc = MapDocument.model_validate_json(map_text)
    # a SELECTION study (it chose between tied alternatives, FS-23) is judged apart, never as final validation
    role_of = {s.study_id: acceptance_role(s.assignment) for s in map_doc.studies}
    # External validation judges fasted and fed as separate groups (MS-01 §4 S5, §8); elsewhere one group.
    food_of = {s.study_id: s.food_state for s in map_doc.scenarios if s.stage == ctx.stage}
    group_of = food_of if ctx.stage == "S5" else {}

    # A model system's study is read on its analyte's curve (the engine bundle keeps every selected output by path);
    # one this stage does not gate (a metabolite at a parent stage, a mass sum: MS-01 v1.3 §6.5) is reported beside
    # the gate, not in it.
    stage_scenarios = {s.study_id: s for s in map_doc.scenarios if s.stage == ctx.stage}
    reported: set[str] = set()
    not_read: list[str] = []
    simulated = []
    for study_id, prof in profiles_doc["profiles"].items():
        scenario = stage_scenarios.get(study_id)
        concentrations = prof.get("concentrations", [])
        if scenario is not None and scenario.analyte_output and scenario.analyte_output != prof.get("path"):
            output = (prof.get("outputs") or {}).get(scenario.analyte_output)
            if output is None or output.get("unit") != prof.get("unit"):
                not_read.append(f"{study_id}: the engine returned no {scenario.analyte_output!r} in "
                                f"{prof.get('unit')}; not evaluated")
                continue
            concentrations = output["concentrations"]
        if scenario is not None and not scenario.gated:
            reported.add(study_id)
        simulated.append(SimulatedProfile(
            study_id=study_id, role=role_of.get(study_id, "validation"),
            times=prof.get("times_min", []), concentrations=concentrations, group=group_of.get(study_id, ""),
            analyte=(scenario.analyte or "") if scenario is not None else "",  # its own acceptance group (MS-01 v1.3)
        ))
    observed_doc = _load_local_json(ctx.observed_uri) if ctx.observed_uri else {}
    def _window(pk: dict) -> tuple[float | None, float | None]:
        """The sampled interval, so the prediction is reduced over the same interval as the observation."""
        profile = pk.get("profile") or {}
        times = profile.get("times") or []
        if not times:
            return None, None
        # Simulated times are minutes; observed profiles are stored canonical (minutes) since campaign:prepare
        # normalises them, but convert defensively so an hours-based profile is never cut at the wrong time.
        factor = minutes_per(profile.get("time_unit", "min"))
        return min(times) * factor, max(times) * factor

    def _sample_times(pk: dict) -> tuple[float, ...] | None:
        profile = pk.get("profile") or {}
        times = profile.get("times") or []
        if not times:
            return None
        factor = minutes_per(profile.get("time_unit", "min"))
        return tuple(float(t) * factor for t in times)

    infusion = {s.study_id: s.infusion_time_min for s in map_doc.scenarios if s.route.startswith("iv")}
    observed = {}
    for study_id, pk in (observed_doc or {}).items():
        t_first, t_last = _window(pk)
        values = (pk.get("profile") or {}).get("values")
        observed[study_id] = ObservedPK(auc=pk.get("auc"), cmax=pk.get("cmax"), tmax=pk.get("tmax"),
                                        thalf=pk.get("thalf"), t_first=t_first, t_last=t_last,
                                        sample_times=_sample_times(pk),
                                        sample_values=tuple(float(v) for v in values) if values else None,
                                        infusion_time=infusion.get(study_id))

    # judged by the criteria the MAP was signed with and its internal target (D-35), not the ruleset file of today
    assessment = assess_round(simulated, observed, model_risk=map_doc.model_risk, reported=frozenset(reported),
                              ruleset=map_doc.acceptance.as_ruleset(),
                              internal_target_pe=map_doc.acceptance.internal_target_pe)
    activity.logger.info(
        "evaluate_round %s %s round %d: gate=%s studies=%d",
        ctx.campaign_id, ctx.stage, ctx.round_index, assessment.gate_passed, len(assessment.studies),
    )
    return RoundEvaluation(
        gate_passed=assessment.gate_passed, acceptable=assessment.gate_passed,
        metrics=assessment.metrics, findings=list(assessment.findings) + not_read,
    )


def _ratio(predicted: float | None, observed: float | None) -> float | None:
    return predicted / observed if predicted and observed and observed > 0 else None


def _stage_candidates(stage: str, cpf=None) -> tuple[str, ...]:
    """The stage's candidate tokens (MS-01 §4 `STAGE_PLAN`), and at S2 each elimination token (`S2_ELIMINATION`) the
    signed CPF lets S2 fit: the plan's switch (T1c, the owner's decision 2026-12-06) reaches the campaign as fit policies
    at S2, signed with the MAP; without one S2 fits no clearance."""
    from pbpk_domain.campaign.map import S2_ELIMINATION, STAGE_PLAN
    from pbpk_domain.fit_spec import resolve_fit_ids

    base = tuple(STAGE_PLAN.get(stage, {}).get("fit_candidates", ()))
    if stage != "S2" or cpf is None:
        return base
    allowed = tuple(t for t in S2_ELIMINATION if any(
        (r := cpf.get(pid)) is not None and r.fittable_at("S2") for pid in resolve_fit_ids(cpf, t)))
    return (*base, *(t for t in allowed if t not in base))


def _fittable_candidates(cpf, candidates: tuple[str, ...], stage: str, system=None) -> tuple[str, ...]:
    """Keep only the stage's fit candidates this CPF can actually fit.

    A candidate that resolves to no parameter (a hepatic enzyme clearance on a renally cleared compound), or
    to one with no bounds, or one whose fit policy does not permit this stage, or one with no harvested engine
    path, cannot change anything. Offering it anyway burns a round on a no-op and can exhaust the round budget
    before the candidate that would have worked is ever tried.
    """
    from pbpk_domain.cpf.formulations import weibull_parameter_path
    from pbpk_domain.cpf.models import ParameterStatus
    from pbpk_domain.fit_spec import fit_owner, resolve_fit_ids
    from pbpk_domain.pksim_paths import ParameterPathError, pksim_parameter_path

    keep: list[str] = []
    for target in candidates:
        for fit_id in resolve_fit_ids(cpf, target, system):
            owner, pid = fit_owner(cpf, fit_id, system)  # another compound's parameter in a model system (D-25)
            record = owner.get(pid)
            if owner is not cpf and pid.startswith("form."):
                continue  # formulations are the fitted compound's (fit_spec._paths)
            if record is None or (record.value is None and record.status is not ParameterStatus.DERIVED):
                continue  # a DERIVED one with no value is PK-Sim's calculated one: its fit starts from PK-Sim's value
            policy = record.fit_policy
            if policy is not None and policy.stage and stage not in policy.stage:
                continue  # MS-01: this parameter may not be fitted at this stage
            if policy is None and record.plausibility is None:
                continue  # nothing to bound the fit with
            if weibull_parameter_path(pid, protocol="<protocol>") is None:  # formulation paths are per simulation
                try:
                    pksim_parameter_path(record, compound=owner.compound)
                except ParameterPathError:
                    continue  # no engine path: the fit could not be applied even if it ran
            keep.append(target)
            break
    return tuple(keep)


def _subject_candidates(cpf, system, subject: tuple[str, ...], candidates: tuple[str, ...], stage: str) -> tuple[str, ...]:
    """The stage's candidate tokens the subject's compounds can each fit (MS-01 v1.3 §6.5): read on each compound's own
    CPF, and `formation` on the compound that forms it (`pbpk_domain.system.formation_targets`)."""
    from pbpk_domain.fit_spec import qualify
    from pbpk_domain.system import formation_targets

    if system is None or subject == (cpf.compound,):
        return _fittable_candidates(cpf, candidates, stage, system)
    keep = []
    for token in candidates:
        ok = True
        for member in subject:
            if token == "formation":
                targets = tuple(qualify(c, pid, cpf.compound) for c, pid in formation_targets(system, member))
                ok = ok and bool(targets) and all(_fittable_candidates(cpf, (t,), stage, system) for t in targets)
            else:
                ok = ok and bool(_fittable_candidates(cpf, (qualify(member, token, cpf.compound),), stage, system))
        if ok:
            keep.append(token)
    return tuple(keep)


def _qualify_action(action: str, subject: tuple[str, ...], fitted: str, system) -> str | None:
    """A diagnosed action for the compounds a study informs (MS-01 v1.3 §6.5). A fit names each member's parameter
    (``<compound>::<id>``; a racemic sum fits both enantiomers', joined by ``+``), and ``formation`` the forming rate.
    A method branch or switch belongs to the fitted compound alone; the fit-level actions apply as they are."""
    from pbpk_domain.fit_spec import qualify
    from pbpk_domain.system import formation_targets

    op, _, target = action.partition(" ")
    if op == "fit":
        parts: list[str] = []
        for member in subject:
            if target == "formation":
                parts += [qualify(c, pid, fitted) for c, pid in (formation_targets(system, member) if system else ())]
            else:
                parts.append(qualify(member, target, fitted))
        return f"fit {'+'.join(dict.fromkeys(parts))}" if parts else None
    if subject == (fitted,) or op in ("switch_algorithm", "fix_and_refit"):
        return action
    return None


_NOT_FORCED = ("all permitted actions for the matched diagnosis have already been tried",
               "no diagnostic rule matched the round's evidence")


def _merge_diagnoses(diagnoses):
    """One round diagnosis from each subject's (fitted parent first): an escalate rule anywhere escalates the round; else
    every subject's actions, in order; else the first subject's reason."""
    from pbpk_domain.diagnostics import Diagnosis

    if len(diagnoses) == 1 and tuple(diagnoses[0][2]) == diagnoses[0][1].permitted_actions:
        return diagnoses[0][1]  # one compound: exactly as diagnosed
    evidence = tuple(sorted({e for _s, found, _a in diagnoses for e in found.evidence}))
    causes = tuple(dict.fromkeys(c for _s, found, _a in diagnoses for c in found.causes))
    forced = next((found for _s, found, _a in diagnoses if found.escalate and found.reason not in _NOT_FORCED), None)
    if forced is not None:
        return Diagnosis(evidence=evidence, causes=causes, permitted_actions=(), escalate=True, reason=forced.reason)
    permitted = tuple(dict.fromkeys(a for _s, _f, actions in diagnoses for a in actions))
    if permitted:
        return Diagnosis(evidence=evidence, causes=causes, permitted_actions=permitted, escalate=False)
    first = diagnoses[0][1]
    reason = _NOT_FORCED[0] if any(found.permitted_actions for _s, found, _a in diagnoses) else (first.reason or _NOT_FORCED[1])
    return Diagnosis(evidence=evidence, causes=causes, permitted_actions=(), escalate=True, reason=reason)


def _decide_pairs(ctx: RoundContext, diagnosis, map_doc):
    """MS-01's fix_and_refit for each non-identifiable pair the diagnosis permits (PI-2b): name which parameter is fixed
    at its signed source value and which refitted, or, where the signed sources cannot decide, escalate the round to the
    modeller rather than guess (the owner's rule of 2026-10-25)."""
    from pbpk_domain.diagnostics import Diagnosis
    from pbpk_domain.identifiability import choose_fixed

    if diagnosis.escalate:
        return diagnosis, []
    signed = {p.id: p for p in map_doc.cpf_parameters}
    notes: list[str] = []
    for action in diagnosis.permitted_actions:
        op, _, target = action.partition(" ")
        if op != "fix_and_refit":
            continue
        a, _, b = target.partition("|")
        choice = choose_fixed(a, b, signed)
        if isinstance(choice, str):
            reason = (f"non-identifiable pair {a} and {b} (|r| > 0.95): {choice}; which one to fix is the modeller's "
                      "decision (MS-01 fix_and_refit)")
            return Diagnosis(evidence=diagnosis.evidence, causes=diagnosis.causes, permitted_actions=(), escalate=True,
                             reason=reason), []  # the round's escalation note names the reason
        notes.append(f"Round {ctx.round_index}: {a} and {b} are not identifiable together (|r| > 0.95); if refitted, "
                     f"{choice.fixed} is fixed at its signed source value and {choice.refit} refitted ({choice.reason})")
    return diagnosis, notes


def _off(ratio: float | None, thresholds: dict) -> bool:
    """A predicted/observed ratio outside the ruleset's diagnostic band (ratio_low .. ratio_high)."""
    return ratio is not None and not float(thresholds["ratio_low"]) <= ratio <= float(thresholds["ratio_high"])


@activity.defn(name="diagnose_round")
def diagnose_round(ctx: RoundContext, evaluation: RoundEvaluation) -> RoundDiagnosis:
    """Map the round's evidence to permitted actions with the deterministic diagnostics ruleset (MS-01 §5).

    Builds each study's PK residuals from the evaluation metrics and the MAP scenario (route, dose), then
    calls `pbpk_domain.diagnostics.diagnose` with the stage's permitted candidates/branches, skipping actions
    already tried. Evidence that needs a profile-shape or fit analysis not yet wired (early-phase residuals,
    secondary peaks, at-bound / correlation / optimiser-agreement signals) simply does not fire; the
    PK-ratio-driven rules (clearance, absorption rate, dose dependence) are active, and on the post-fit pass the
    fit's optimiser evidence (parameters at a bound, correlated pairs, start agreement). With no MAP, or no
    rule matching, the round escalates rather than inventing an action."""
    map_text = _load_local_text(ctx.map_uri) if ctx.map_uri else None
    if map_text is None:
        return RoundDiagnosis(evidence=[], permitted_actions=[], escalate=True,
                              escalation_reason="diagnostics: MAP not locally loadable (object-store I/O pending)")

    from pbpk_domain.campaign.map import METABOLITE_STAGE, STAGE_PLAN, MapDocument
    from pbpk_domain.diagnostics import FitSignals, StudyResidual, diagnose, load_diag_ruleset
    from pbpk_domain.system import subjects

    map_doc = MapDocument.model_validate_json(map_text)
    plan = STAGE_PLAN.get(ctx.stage, {})
    candidates = tuple(plan.get("fit_candidates", ()))
    if ctx.stage == METABOLITE_STAGE:
        candidates = tuple(c.split("::", 1)[1] for c in candidates)  # "{metabolite}::…": each metabolite below
    cpf_text = _load_local_text(ctx.cpf_uri)
    cpf = system = None
    if cpf_text is not None:
        from pbpk_domain.cpf import CPF

        cpf = CPF.model_validate_json(cpf_text)
        system = _round_system(ctx, cpf)
        if ctx.stage == "S2":
            candidates = _stage_candidates("S2", cpf)   # with the elimination the signed plan lets S2 fit (T1c)
    scenarios = {s.study_id: s for s in map_doc.scenarios}
    staged = {s.study_id: s for s in map_doc.scenarios if s.stage == ctx.stage}
    thresholds = load_diag_ruleset()["thresholds"]
    # Each study diagnoses the compounds it informs (MS-01 v1.3 §6.5): the fitted parent's own data its parameters, a
    # co-parent's or a metabolite's data that compound's, a racemic sum both enantiomers'. A study the stage does not
    # gate (a metabolite at a parent stage, a mass sum) diagnoses nothing (multi-compound phase 2, PR 1).
    groups: dict[tuple[str, ...], list[StudyResidual]] = {}
    for st in evaluation.metrics.get("studies", []):
        if not st.get("gated", True):
            continue
        sid = st["study_id"]
        scenario = staged.get(sid) or scenarios.get(sid)
        subject = ((cpf.compound,) if cpf is not None else ("",)) if system is None or scenario is None \
            else subjects(system, scenario.analyte, cpf.compound)
        if not subject:
            continue
        groups.setdefault(subject, []).append(StudyResidual(
            study_id=sid, role=st.get("role", "fitting"),
            route="iv" if (scenario is not None and scenario.route.startswith("iv")) else "oral",
            # a per-kg dose is not comparable with absolute ones in the dose-normalised trend, nor is a phased regimen's
            # first dose (a loading dose then maintenance): left out of it
            dose_mg=(scenario.dose_mg if scenario is not None and not scenario.dose_per_kg and not scenario.dose_phases
                     else None),
            auc_ratio=_ratio(st.get("predicted_auc"), st.get("observed_auc")),
            cmax_ratio=_ratio(st.get("predicted_cmax"), st.get("observed_cmax")),
            tmax_ratio=_ratio(st.get("predicted_tmax"), st.get("observed_tmax")),
            thalf_ratio=_ratio(st.get("predicted_thalf"), st.get("observed_thalf")),
            observed_auc=st.get("observed_auc"), auc_in_limits=st.get("auc_in_limits"),
            early_phase_off=_off(st.get("early_ratio"), thresholds),
            vss_off=_off(st.get("vss_ratio"), thresholds),
        ))
    signals = ctx.fit_signals or {}
    fit = FitSignals(
        at_bound=tuple(signals.get("at_bound") or ()),
        correlated_pairs=tuple(tuple(p) for p in signals.get("correlated_pairs") or () if len(p) == 2),
        starts_agreement=signals.get("starts_agreement"),
    )
    fitted = cpf.compound if cpf is not None else ""
    order = {c.compound: i for i, c in enumerate(system.compounds)} if system is not None else {}
    if not groups:
        groups[(fitted,)] = []
    diagnoses = []
    notes: list[str] = []
    for subject in sorted(groups, key=lambda subj: (subj != (fitted,), order.get(subj[0], 0))):
        own = subject == (fitted,)
        usable = candidates if cpf is None else _subject_candidates(cpf, system, subject, candidates, ctx.stage)
        if own and usable != candidates:
            activity.logger.info(
                "diagnose_round %s %s: fit candidates usable for this CPF: %s (dropped %s)",
                ctx.campaign_id, ctx.stage, ",".join(usable) or "none",
                ",".join(c for c in candidates if c not in usable) or "none",
            )
        if own:
            dropped = [c for c in candidates if c not in usable]
            notes.append(f"Fit candidates the diagnosis may use at {ctx.stage}: {', '.join(usable) or 'none'}"
                         + (f" (not fittable in this CPF: {', '.join(dropped)}: no fit bounds, or no such parameter or "
                            "engine path)" if dropped else ""))
        found = diagnose(
            groups[subject], stage=ctx.stage, stage_candidates=usable,
            stage_branches=plan.get("branches", ()) if own else (),
            actions_tried=ctx.actions_tried if own else (), fit=fit,
        )
        actions = [q for a in found.permitted_actions
                   if (q := _qualify_action(a, subject, fitted, system)) and q not in ctx.actions_tried]
        diagnoses.append((subject, found, actions))
    diagnosis = _merge_diagnoses(diagnoses)
    diagnosis, fix_notes = _decide_pairs(ctx, diagnosis, map_doc)
    notes.extend(fix_notes)
    activity.logger.info(
        "diagnose_round %s %s round %d: causes=%s actions=%d escalate=%s",
        ctx.campaign_id, ctx.stage, ctx.round_index, list(diagnosis.causes), len(diagnosis.permitted_actions), diagnosis.escalate,
    )
    if diagnosis.escalate or not diagnosis.permitted_actions:
        notes.append(f"Round {ctx.round_index}: causes {', '.join(diagnosis.causes) or 'none found'}; actions tried "
                     f"{', '.join(ctx.actions_tried) or 'none'}; no permitted action left"
                     + (f" ({diagnosis.reason})" if diagnosis.reason else ""))
    return RoundDiagnosis(
        evidence=list(diagnosis.evidence), causes=list(diagnosis.causes),
        permitted_actions=list(diagnosis.permitted_actions),
        escalate=diagnosis.escalate, escalation_reason=diagnosis.reason, notes=notes,
    )


@activity.defn(name="choose_action")
def choose_action(ctx: RoundContext, diagnosis: RoundDiagnosis) -> ActionChoice:
    """Choose the next action from the diagnostics' permitted set via the strategist (T-15).

    The strategist may only choose among `diagnosis.permitted_actions`; with no per-tenant model configured it
    returns the first not-yet-tried permitted action (the deterministic path the workflow uses today). Enabling
    the LLM strategist means passing `decider=strategist.llm_decider(make_llm(policy))` and a `log_step` that
    appends to `agent_steps` — both land when per-tenant agents and that table are wired."""
    from modeler_agents.strategist import StrategyContext, decide

    choice = decide(StrategyContext(
        stage=ctx.stage, permitted_actions=tuple(diagnosis.permitted_actions), actions_tried=tuple(ctx.actions_tried),
        evidence=tuple(diagnosis.evidence), causes=tuple(diagnosis.causes),
    ))
    return ActionChoice(
        action_id=choice.action_id, rationale=choice.rationale,
        parameters_to_fit=list(choice.parameters_to_fit),
        bounds_override={k: list(v) for k, v in choice.bounds_override.items()} if choice.bounds_override else None,
        source=choice.source,
    )


@activity.defn(name="record_round")
async def record_round(record: RoundRecord) -> None:
    """Persist the round as an append-only, audited record (CPF before/after, chosen action, metrics),
    getting-or-creating the campaign and stage rows. Without a database the round is only logged."""
    store = _campaign_store()
    if store is None:
        ctx = record.context
        activity.logger.info(
            "record_round %s %s round %d gate=%s action=%s",
            ctx.campaign_id, ctx.stage, ctx.round_index, record.evaluation.gate_passed,
            record.choice.action_id if record.choice else None,
        )
        return
    await store.record_round(record)


CAMPAIGN_ACTIVITIES = [
    plan_campaign,
    plan_stage,
    prepare_vpc_jobs,
    evaluate_vpc,
    resume_campaign,
    build_round_snapshot,
    prepare_round_job,
    collect_pkml_inputs,
    run_round,
    evaluate_round,
    diagnose_round,
    choose_action,
    record_round,
]
