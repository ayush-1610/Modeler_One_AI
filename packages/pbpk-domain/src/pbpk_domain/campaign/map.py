"""The Modeling Analysis Plan (MAP), generated from the standard (MS-01 §9, task T-16).

The MAP is the signed, versioned plan a campaign runs against: objective and context of use, the CPF
parameter table with source and fit policy, the study catalogue with class/score/assignment and the split
rationale, the per-stage plan (permitted fit candidates, branches, budgets, max rounds), the acceptance
tier and criteria, the diagnostics ruleset version, the engine image and software versions, seeds, and
what triggers escalation. It is generated deterministically from the CPF, studies, split, question and
tier; signing freezes a version, and any change after signing produces a new version whose predecessor's
campaigns are invalidated.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pbpk_domain.acceptance import load_acceptance_ruleset, loosest_internal_target
from pbpk_domain.campaign.split import (
    DEFAULT_DEMOGRAPHICS,
    Assignment,
    DosePhase,
    Meal,
    PublishedIndividual,
    SplitResult,
    StudyClass,
    StudyRecord,
)
from pbpk_domain.cpf.models import CPF
from pbpk_domain.m15 import Rating
from pbpk_domain.system import ModelSystem

# The clearance tokens S2 may also fit where the plan allows it (T1c): S1's clearance candidates.
S2_ELIMINATION: tuple[str, ...] = ("elim.hepatic.{enzyme}.clspec", "elim.hepatic.{enzyme}.kcat",
                                   "elim.hepatic.total.plasma_clearance", "elim.renal.gfr_fraction", "elim.renal.ts_clspec")

# Per-stage fitting plan (MS-01 §4). Candidate ids use `{enzyme}`/`{name}` where the concrete parameter is
# resolved from the CPF at build time. Branches are discrete method choices, compared not fitted.
STAGE_PLAN: dict[str, dict] = {
    "S0": {"fit_candidates": (), "branches": (), "max_rounds": 1},
    "S1": {
        # PK-Sim's Total Hepatic Clearance (one plasma clearance, no enzyme) with the other clearances (the owner's decision
        # 2026-12-07, T1; UNVERIFIED)
        "fit_candidates": ("elim.hepatic.{enzyme}.clspec", "elim.hepatic.{enzyme}.kcat", "elim.hepatic.total.plasma_clearance",
                           "transp.{name}.kcat", "phys.logp", "elim.renal.gfr_fraction", "elim.renal.ts_clspec",
                           "perm.cellular", "bind.fu"),
        "branches": ("dist.partition_method", "dist.permeability_method"),
        "max_rounds": 4,
    },
    # S2 fits absorption, never the clearance S1 identified from IV disposition data (the owner's decision 2026-12-06,
    # T1c; UNVERIFIED): hepatic Km and Vmax stay (saturable first-pass). `S2_ELIMINATION` above is added only where the
    # plan allows it (a person's switch, with a reason; on by default when no study trains S1), signed with the MAP.
    "S2": {
        "fit_candidates": ("perm.intestinal", "phys.solubility.ref", "elim.ehc_fraction",
                           "elim.hepatic.{enzyme}.km", "elim.hepatic.{enzyme}.vmax", "transp.{name}.kcat"),
        "branches": (),
        "max_rounds": 4,
    },
    "S3": {"fit_candidates": ("form.{name}.weibull.t50", "form.{name}.weibull.shape", "food.fed_solubility_factor"),
           "branches": (), "max_rounds": 2},
    # MS-01 v1.3 §6.5 (UNVERIFIED, D-25): a model system's metabolites fitted to their own data, after the parent's
    # stages. `{metabolite}` is each metabolite the stage's studies measure; `formation` is the rate of the process
    # that forms it, on the compound that forms it (`pbpk_domain.system.formation_targets`). Planned only when the MAP
    # has a metabolite study to fit (generate_map).
    "SM": {"fit_candidates": ("{metabolite}::elim.hepatic.{enzyme}.clspec", "{metabolite}::elim.hepatic.{enzyme}.kcat",
                              "{metabolite}::transp.{name}.kcat", "{metabolite}::elim.renal.gfr_fraction",
                              "{metabolite}::formation", "{metabolite}::phys.logp"),
           "branches": (), "max_rounds": 4},
    # MS-01 v1.1 (UNVERIFIED, D-04): one joint fit of the parameters S1–S3 (and SM, v1.3) fitted, over every internal
    # study
    "SJ": {"fit_candidates": ("fitted in S1–S3",), "branches": (), "max_rounds": 1},
    "S4": {"fit_candidates": (), "branches": (), "max_rounds": 1},
    "S5": {"fit_candidates": (), "branches": (), "max_rounds": 1},
    "S6": {"fit_candidates": (), "branches": (), "max_rounds": 1},
    "S7": {"fit_candidates": (), "branches": (), "max_rounds": 1},
}

# Campaign-budget split (MS-01 §7; v1.1 UNVERIFIED, D-04: S1 20 %, S2 20 %, S3 7 %, SJ 15 %, the rest unchanged).
BUDGET_FRACTION = {"S0": 0.01, "S1": 0.20, "S2": 0.20, "S3": 0.07, "SJ": 0.15, "S4": 0.05, "S5": 0.05, "S6": 0.20,
                   "S7": 0.07}
# MS-01 v1.3 §7 (UNVERIFIED, D-25): when SM is planned it takes 10 % of the campaign and every other stage keeps 90 % of
# its share, so the total stays the campaign budget.
SM_BUDGET_FRACTION = 0.10
MS01_VERSION = "1.4 (SJ, feedback cycles, metabolite stage SM, GFR-fraction ceiling UNVERIFIED)"

# Stage kinds (MS-01 §4). S1–S3 are round loops that may fit; S4/S5 simulate the final CPF once and judge it,
# never fitting — a validation failure escalates rather than refits.
FIT_STAGES = ("S1", "S2", "S3")
VALIDATION_STAGES = ("S4", "S5")
# MS-01 v1.3 §6.5: SM fits a model system's metabolites after the parent's stages. The training stages are the round
# loops that may fit, in order: SJ refines what they fitted, and the no-regression gate re-judges them.
METABOLITE_STAGE = "SM"
TRAINING_STAGES = (*FIT_STAGES, METABOLITE_STAGE)

# Which stage each internal study class trains. Every study that trains a stage is re-simulated in S4.
_CLASS_STAGE = {
    StudyClass.IV_SD: "S1",
    StudyClass.PO_SOL_FASTED: "S2",
    StudyClass.PO_IR_FASTED: "S2",
    StudyClass.PO_FED: "S3",
}
# External studies S5 simulates: fasted, fed, multiple dose, other dose, other formulation (MS-01 §4 S5).
# DDI / PGX / SPECIAL / PRECLINICAL studies validate their S6 application instead (MS-01 §3.3 rule 4).
_S5_CLASSES = frozenset({
    StudyClass.IV_SD, StudyClass.PO_SOL_FASTED, StudyClass.PO_IR_FASTED, StudyClass.PO_FED,
    StudyClass.PO_MD, StudyClass.PO_MR, StudyClass.PO_OTHER,
})
# Why a stage with no scenario is skipped. Each is a documented limitation, carried into the stage's findings.
_SKIP_REASON = {
    "S1": "No internal IV study: S1 has nothing to fit; distribution and clearance are identified from oral data "
          "at S2 (MS-01 decision tree §6.1).",
    "S2": "No internal fasted oral single-dose study: S2 has nothing to fit; oral exposure is predicted, not "
          "fitted (MS-01 decision tree §6.2).",
    "S3": "No internal fed or formulation study: S3 has nothing to fit; fed exposure, where relevant, is predicted "
          "and judged in S5 (MS-01 decision tree §6.7).",
    "SM": "No internal study measures a metabolite with its own data: SM has nothing to fit (MS-01 §6.5).",
    "S4": "No study was fitted, so there is nothing to validate internally.",
    "S5": "No external study: external validation is not achievable — a documented limitation (MS-01 §3.3 rule 2).",
    "S6": "No internal study to predict from: sensitivity and uncertainty need the validated simulations of S4.",
}

ESCALATION_TRIGGERS = (
    "maximum rounds reached without passing the gate",
    "stage time budget exhausted",
    "a fitted parameter sits at its bound",
    "two fitted parameters correlate > 0.95 after fixing one",
    "CV > 50% on a parameter the question of interest depends on",
    "no permitted diagnostic action left to try",
    "multiple-dose accumulation mismatch (possible time-dependent clearance)",
    "external validation fails (decision tree §6.6)",
)


class MapStatus(str, Enum):
    DRAFT = "DRAFT"
    SIGNED = "SIGNED"


class MapBounds(BaseModel):
    """A fitted parameter's bounds as the plan set them (the CPF's fit policy)."""

    model_config = ConfigDict(frozen=True)
    lower: float
    upper: float
    scale: str = "linear"


class MapParameter(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    value: float | str | None
    unit: str | None
    status: str
    source: str | None
    fittable_stages: tuple[str, ...] = ()
    # what the run may fit within (R4d): the fit policy's bounds, and the plausibility range the run falls back on
    # (fit_spec). Left out of the content hash when unset, so a MAP without them hashes as it did before.
    bounds: MapBounds | None = None
    plausibility: tuple[float, float] | None = None
    # the evidence grade (A–D) of the source the value came from, as the review showed it at signing: MS-01's "the
    # more reliable source" when a non-identifiable pair is fixed and refitted (PI-2b). The CPF does not carry it.
    grade: str | None = None


# MapParameter fields left out of the content hash when unset (signatures given before they existed stay valid)
_HASHED_WHEN_SET = ("bounds", "plausibility", "grade")
# ...and of those, what the campaign's CPF also carries, so a run is compared with its MAP on them (D-36)
_COMPARED_WHEN_SET = ("bounds", "plausibility")


class MapFitGroup(BaseModel):
    """Parameters fitted as one through a factor (the CPF's fit group, PI-4 B2), as signed: each member at f x its
    current value, f within [lower, upper] on ``scale``; why, and where the members' split comes from."""

    model_config = ConfigDict(frozen=True)
    name: str
    members: tuple[str, ...]
    lower: float
    upper: float
    scale: str = "log"
    reason: str
    split_source: str


def map_fit_groups(cpf: CPF) -> tuple[MapFitGroup, ...]:
    return tuple(MapFitGroup(name=g.name, members=g.members, lower=g.lower, upper=g.upper, scale=g.scale.value,
                             reason=g.reason, split_source=g.split_source) for g in cpf.fit_groups)


class MapStudy(BaseModel):
    model_config = ConfigDict(frozen=True)
    study_id: str
    study_class: str
    score: float
    assignment: str


class MapStagePlan(BaseModel):
    model_config = ConfigDict(frozen=True)
    stage: str
    budget_seconds: int
    fit_candidates: tuple[str, ...]
    branches: tuple[str, ...]
    max_rounds: int


class MapScenario(BaseModel):
    """One internal study's simulation plan — what `build_round_snapshot` turns into a simulation.

    Carries the studied individual's demographics (population, sex, age) so the round build can construct the
    PK-Sim individual; ``infusion_time_min`` is the IV infusion duration (required for an IV scenario)."""
    model_config = ConfigDict(frozen=True)
    study_id: str
    stage: str
    route: str
    dose_mg: float
    dose_per_kg: bool = False  # dose_mg per kg body weight (PK-Sim InputDose in mg/kg)
    infusion_time_min: float | None
    formulation: str
    food_state: str
    meal_template: str | None
    meals: tuple[Meal, ...] = ()  # every meal as given (StudyRecord.meals)
    inactive_processes: dict[str, tuple[str, ...]] = Field(default_factory=dict)  # StudyRecord.inactive_processes
    default_simulation_values: tuple[str, ...] = ()  # StudyRecord.default_simulation_values
    solver: dict[str, float] = Field(default_factory=dict)  # StudyRecord.solver
    water_ml_per_kg: float | None = None  # StudyRecord.water_ml_per_kg
    n_subjects: int
    population: str
    sex: str
    age_years: float
    weight_kg: float | None = None
    height_cm: float | None = None
    study_class: str = ""
    formulation_name: str | None = None  # the CPF formulation a solid oral study used (form.{name}.*)
    # Multiple-dose regimen (a dose every `dosing_interval_h`, `n_doses` times); None for a single dose.
    dosing_interval_h: float | None = None
    n_doses: int | None = None
    # A regimen whose doses differ (loading, then maintenance), phase by phase (StudyRecord.dose_phases).
    dose_phases: tuple[DosePhase, ...] = ()
    # The study's last sampling time: the simulation must cover it, or the prediction is scored on a shorter
    # window than the observation.
    sim_end_time_h: float | None = None
    # A reference model's own individual for this study (physiology and expression that differ from the main one).
    published_individual: PublishedIndividual | None = None
    # A model system's analyte the study measures and the product it administers (None: the single compound).
    analyte: str | None = None
    product: str | None = None
    # the analyte's simulation output (a compound's plasma or a published sum observer) and whether the study enters
    # the acceptance gate and the fit — phase 1: only the fitted parent's plasma (owner decision 3, 2026-09-24)
    analyte_output: str | None = None
    gated: bool = True
    # The VPC population's age range (the study's own, else the MS-01 default ±10 y around the mean; `vpc.age_range`).
    vpc_age_min: float | None = None
    vpc_age_max: float | None = None
    # The study's share of women (%) for its population runs (VPC, virtual BE): `Demographics.proportion_of_females`.
    # None: not stated, the population is all `sex` (a MAP limitation). Left out of the content hash when unset.
    proportion_of_females: float | None = None


class MapAcceptance(BaseModel):
    model_config = ConfigDict(frozen=True)
    tier: str
    ruleset: str
    criteria: dict
    # a stricter target than the tier, |prediction error| ≤ this % for the internal groups' AUC and Cmax (MS-01 §8),
    # never looser than the tier. Left out of the content hash when unset.
    internal_target_pe: float | None = None

    def as_ruleset(self) -> dict[str, Any]:
        """The criteria this MAP recorded, as `acceptance.evaluate` takes them: a campaign is judged by the criteria
        that were signed, not by the ruleset file at run time (D-35)."""
        ruleset_id, _, version = self.ruleset.partition("@")
        return {"id": ruleset_id, "version": version, "tiers": {self.tier: self.criteria}}


class MapSignature(BaseModel):
    model_config = ConfigDict(frozen=True)
    printed_name: str
    meaning: str
    signed_at: datetime
    signature_id: str | None = None
    content_sha256: str = ""


class MapApplication(BaseModel):
    """An application the question of interest pins (T-31): its analysis template, pinned by version, and the
    person's inputs to it. An input the template marks ``never_default`` is the person's to give; until it is
    given the application names it (`problems`) and the MAP cannot be signed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    template: str
    template_version: str
    inputs: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def pinned(cls, template: str, inputs: Mapping[str, Any] | None = None) -> MapApplication:
        """The application at the registry's current version of `template`; raises KeyError for an unknown one."""
        from pbpk_domain.analysis_templates import load_template

        return cls(template=template, template_version=load_template(template).version, inputs=dict(inputs or {}))

    def problems(self, cpf: CPF | None = None) -> list[str]:
        """What stops this application from running: an unknown or moved template, a missing or invalid input, and
        (given the CPF) a formulation input that names no CPF formulation. Empty when it can run."""
        from pbpk_domain.analysis_templates import check_inputs, load_template
        from pbpk_domain.cpf.formulations import formulation_names

        try:
            template = load_template(self.template)
        except KeyError:
            return [f"{self.template}: no such analysis template"]
        if template.version != self.template_version:
            return [f"{self.template}: the MAP pins version {self.template_version}, the registry has {template.version}"]
        out = [f"{self.template}: {line}" for line in check_inputs(template, self.inputs)]
        if cpf is not None:
            names = formulation_names(cpf)
            for spec in template.inputs:
                value = self.inputs.get(spec.id)
                if spec.kind == "formulation" and isinstance(value, str) and value.strip() and value not in names:
                    out.append(f"{self.template}: {spec.label}: {value!r} is not a CPF formulation"
                               f" ({', '.join(names) or 'the CPF defines none'})")
        return out


class MapRiskAssessment(BaseModel):
    """The ICH M15 model risk assessment (§2.1.5) as Start recorded it, under the MAP's hash (the owner's item 5 of
    2026-11-02): each rating and why it is what it is (a person's words, or an agent's draft a person confirmed), why the
    tier when the two ratings differ, and each rating a person kept against the intake agent's suggestion, with the
    person's reason."""

    model_config = ConfigDict(frozen=True)
    influence: str | None = None
    influence_why: str = ""
    consequence: str | None = None
    consequence_why: str = ""
    tier_justification: str = ""
    kept_against_suggestion: tuple[str, ...] = ()


class MapDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: int = 1
    compound: str
    objective: str
    context_of_use: str
    food_effect_in_question: bool
    model_risk: Rating
    cpf_parameters: tuple[MapParameter, ...]
    studies: tuple[MapStudy, ...]
    split_rationale: tuple[str, ...]
    split_limitations: tuple[str, ...]
    stage_plan: tuple[MapStagePlan, ...]
    scenarios: tuple[MapScenario, ...]
    diagnostics_ruleset_version: str
    acceptance: MapAcceptance
    engine_image_digest: str
    software_versions: dict[str, str]
    seeds: dict[str, int]
    escalation_triggers: tuple[str, ...] = ESCALATION_TRIGGERS
    status: MapStatus = MapStatus.DRAFT
    signature: MapSignature | None = None
    supersedes_sha256: str | None = None
    # a model system's content hash (pbpk_domain.system.ModelSystem.sha256) when the campaign simulates one
    model_system_sha256: str | None = None
    # the applications the question of interest pins (T-31, e.g. VBE): each runs at S6 from the final CPF
    applications: tuple[MapApplication, ...] = ()
    # the ICH M15 assessment behind `model_risk`, as Start recorded it. Left out of the content hash when unset.
    risk_assessment: MapRiskAssessment | None = None
    # parameters fitted as one through a factor (PI-4 B2), as a person chose them. Left out of the hash when none.
    fit_groups: tuple[MapFitGroup, ...] = ()

    # --- identity & lifecycle --------------------------------------------------------------------

    def content_sha256(self) -> str:
        """Hash of the plan's substance (everything except its status, signature and this hash). A MAP with no
        application, no parameter bounds or plausibility, no internal target, no M15 assessment, no fit group and no
        stated sex share hashes as it did before those existed, so the signatures already given stay valid."""
        exclude = ({"status", "signature"} | (set() if self.applications else {"applications"})
                   | (set() if self.risk_assessment is not None else {"risk_assessment"})
                   | (set() if self.fit_groups else {"fit_groups"}))
        content = self.model_dump(mode="json", exclude=exclude)
        for parameter in content["cpf_parameters"]:
            for key in _HASHED_WHEN_SET:
                if parameter.get(key) is None:
                    parameter.pop(key, None)
        for scenario in content["scenarios"]:
            if scenario.get("proportion_of_females") is None:
                scenario.pop("proportion_of_females", None)
        if content["acceptance"].get("internal_target_pe") is None:
            content["acceptance"].pop("internal_target_pe", None)
        return hashlib.sha256(json.dumps(content, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def application_problems(self, cpf: CPF | None = None) -> list[str]:
        return [line for application in self.applications for line in application.problems(cpf)]

    def sign(self, *, printed_name: str, meaning: str = "Approved", signature_id: str | None = None,
             when: datetime | None = None) -> MapDocument:
        """Return the signed MAP. The signature binds this version's content hash; a MAP whose application is
        missing an input is refused (a never-defaulted input is never filled in)."""
        if self.status is MapStatus.SIGNED:
            raise ValueError("MAP is already signed; revise it to create a new version")
        if problems := self.application_problems():
            raise ValueError("the MAP's applications are incomplete: " + "; ".join(problems))
        signature = MapSignature(
            printed_name=printed_name, meaning=meaning, signed_at=when or datetime.now(UTC),
            signature_id=signature_id, content_sha256=self.content_sha256(),
        )
        return self.model_copy(update={"status": MapStatus.SIGNED, "signature": signature})

    def revise(self, **changes) -> MapDocument:
        """Return a new DRAFT version with `changes` applied. If this version was signed, the new version
        supersedes it and campaigns bound to this version's hash must be invalidated by the caller."""
        supersedes = self.content_sha256() if self.status is MapStatus.SIGNED else self.supersedes_sha256
        return self.model_copy(update={
            **changes, "version": self.version + 1, "status": MapStatus.DRAFT,
            "signature": None, "supersedes_sha256": supersedes,
        })

    @property
    def invalidates_prior_campaigns(self) -> bool:
        return self.supersedes_sha256 is not None


def map_parameters(cpf: CPF, grades: Mapping[str, str] | None = None) -> tuple[MapParameter, ...]:
    """The MAP's parameter table: each CPF parameter with its source (and that source's grade, when the caller knows
    it), the stages it may be fitted at, and the bounds the run may fit it within."""
    grades = grades or {}
    return tuple(
        MapParameter(
            id=p.id, value=p.value, unit=p.unit, status=p.status.value,
            source=p.provenance.source_type if p.provenance else None,
            fittable_stages=p.fit_policy.stage if p.fit_policy else (),
            bounds=MapBounds(lower=p.fit_policy.lower, upper=p.fit_policy.upper, scale=p.fit_policy.scale.value)
            if p.fit_policy else None,
            plausibility=(p.plausibility.lower, p.plausibility.upper) if p.plausibility else None,
            grade=grades.get(p.id),
        )
        for p in cpf.parameters
    )


_COMPARED = ("value", "unit", "status", "fittable_stages")


def _shown(value: Any) -> str:
    if isinstance(value, MapBounds):
        return f"[{value.lower:g}, {value.upper:g}] {value.scale}"
    if isinstance(value, tuple) and len(value) == 2 and all(isinstance(x, float | int) for x in value):
        return f"[{value[0]:g}, {value[1]:g}]"
    return "none" if value is None or value == () else str(value)


def cpf_differences(doc: MapDocument, cpf: CPF) -> list[str]:
    """Where a campaign's CPF departs from the parameter table its MAP signed (D-36): a parameter on one side only,
    or a different value, unit, status, fit stages, bounds or plausibility range. A MAP signed before the bounds were
    recorded is compared on what it recorded."""
    signed = {p.id: p for p in doc.cpf_parameters}
    run = {p.id: p for p in map_parameters(cpf)}
    out = [f"{pid}: in the signed MAP, not in the campaign's CPF" for pid in sorted(signed.keys() - run.keys())]
    out += [f"{pid}: in the campaign's CPF, not in the signed MAP" for pid in sorted(run.keys() - signed.keys())]
    for pid in sorted(signed.keys() & run.keys()):
        mine, theirs = signed[pid], run[pid]
        fields = [*_COMPARED, *(f for f in _COMPARED_WHEN_SET if f in mine.model_fields_set)]
        changed = [f for f in fields if getattr(mine, f) != getattr(theirs, f)]
        out += [f"{pid}: {f} {_shown(getattr(theirs, f))} in the campaign's CPF, {_shown(getattr(mine, f))} in the "
                "signed MAP" for f in changed]
    # the parameters fitted as one (PI-4 B2): a group on one side only, or with other members, bounds or scale
    signed_groups = {g.name: g for g in doc.fit_groups}
    run_groups = {g.name: g for g in map_fit_groups(cpf)}
    out += [f"fit group {n}: in the signed MAP, not in the campaign's CPF" for n in sorted(signed_groups.keys() - run_groups.keys())]
    out += [f"fit group {n}: in the campaign's CPF, not in the signed MAP" for n in sorted(run_groups.keys() - signed_groups.keys())]
    for name in sorted(signed_groups.keys() & run_groups.keys()):
        mine, theirs = signed_groups[name], run_groups[name]
        out += [f"fit group {name}: {f} {getattr(theirs, f)} in the campaign's CPF, {getattr(mine, f)} in the signed MAP"
                for f in ("members", "lower", "upper", "scale") if getattr(mine, f) != getattr(theirs, f)]
    return out


def _acceptance(model_risk: Rating, internal_target_pe: float | None = None) -> MapAcceptance:
    ruleset = load_acceptance_ruleset()
    tier = ruleset["tiers"][str(model_risk)]
    if internal_target_pe is not None:
        widest = loosest_internal_target(model_risk, ruleset)
        if not 0 < internal_target_pe <= widest + 1e-9:
            raise ValueError(f"the internal target |prediction error| ≤ {internal_target_pe:g} % must be above 0 and no "
                             f"looser than the {model_risk} tier ({widest:.1f} %, MS-01 §8)")
    return MapAcceptance(tier=str(model_risk), ruleset=f"{ruleset['id']}@{ruleset['version']}", criteria=tier,
                         internal_target_pe=internal_target_pe)


def _training_stage(study: StudyRecord, study_class: StudyClass, cpf: CPF, have_solution: bool) -> str | None:
    """The stage an internal study trains. An immediate-release solid trains S2 when it dissolves rapidly (its CPF
    formulation is Dissolved) or when there is no solution study to train S2 (MS-01 §6.3, the tablet is then the S2
    reference with its in-vitro Weibull fixed); otherwise its release is handled in S3 and S2 uses the solution
    studies only (MS-01 §4 S2)."""
    stage = _CLASS_STAGE.get(study_class)
    if study_class is StudyClass.PO_IR_FASTED and have_solution:
        from pbpk_domain.cpf.formulations import DISSOLVED, FormulationError, cpf_formulation, resolve_formulation_name

        try:
            name, _ = resolve_formulation_name(cpf, study.formulation_name)
            if cpf_formulation(cpf, name).type != DISSOLVED:
                return "S3"
        except FormulationError:
            return "S3"  # release not defined: it belongs to the formulation stage, which will say why it cannot build
    return stage


def _scenario_stages(assignment: Assignment, study_class: StudyClass, train: str | None = None) -> tuple[str, ...]:
    """The stages a study is simulated in: an internal study trains its stage and is re-simulated in S4; an
    external study of a core class is judged in S5, and so is a selection study (FS-23), in its own acceptance role.
    Anything else (flagged classes, supportive studies) has no S0–S5 scenario."""
    if assignment is Assignment.INTERNAL:
        train = train or _CLASS_STAGE.get(study_class)
        return (train, "S4") if train else ()
    if assignment in (Assignment.EXTERNAL, Assignment.SELECTION) and study_class in _S5_CLASSES:
        return ("S5",)
    return ()


S5_CLASSES = _S5_CLASSES  # the classes S5 judges externally; the others validate their S6 application


def training_stages(studies: list[StudyRecord], split: SplitResult, cpf: CPF) -> dict[str, str | None]:
    """The stage each INTERNAL study of `split` trains, exactly as the MAP's scenarios place it (None: its class
    trains no stage). Used by the model plan (P5) to check a person's placement against MS-01."""
    by_id = {s.study_id: s for s in studies}
    have_solution = any(r.assignment is Assignment.INTERNAL and r.study_class is StudyClass.PO_SOL_FASTED for r in split.splits)
    return {r.study_id: _training_stage(by_id[r.study_id], r.study_class, cpf, have_solution)
            for r in split.splits if r.assignment is Assignment.INTERNAL}


def _scenarios(studies: list[StudyRecord], split: SplitResult, *, meal_template: str, cpf: CPF | None = None,
               sampling_end_h: Mapping[str, float] | None = None) -> tuple[MapScenario, ...]:
    by_id = {s.study_id: s for s in studies}
    ends = sampling_end_h or {}
    have_solution = any(r.assignment is Assignment.INTERNAL and r.study_class is StudyClass.PO_SOL_FASTED for r in split.splits)
    scenarios = []
    for row in split.splits:
        study = by_id[row.study_id]
        demo = study.demographics or DEFAULT_DEMOGRAPHICS
        multiple = study.is_multiple_dose
        train = _training_stage(study, row.study_class, cpf, have_solution) if cpf is not None else None
        from pbpk_domain.campaign.vpc import age_range

        vpc_ages = age_range(demo.age_years, demo.age_min, demo.age_max)
        for stage in _scenario_stages(row.assignment, row.study_class, train):
            scenarios.append(MapScenario(
                study_id=study.study_id, stage=stage, route=study.route.value, dose_mg=study.dose_mg,
                dose_per_kg=study.dose_per_kg,
                infusion_time_min=study.infusion_time_min,
                formulation=study.formulation.value, food_state=study.food_state.value,
                meal_template=meal_template if study.food_state.value == "fed" else None,
                meals=study.meals, inactive_processes=study.inactive_processes,
                default_simulation_values=study.default_simulation_values, solver=study.solver,
                water_ml_per_kg=study.water_ml_per_kg, n_subjects=study.n,
                population=demo.population, sex=demo.sex.value, age_years=demo.age_years,
                weight_kg=demo.weight_kg, height_cm=demo.height_cm, study_class=row.study_class.value,
                formulation_name=study.formulation_name,
                dosing_interval_h=study.dosing_interval_h if multiple else None,
                n_doses=study.n_doses if multiple else None,
                dose_phases=study.dose_phases,
                sim_end_time_h=ends.get(study.study_id),
                published_individual=study.published_individual,
                analyte=study.analyte, product=study.product,
                vpc_age_min=vpc_ages[0], vpc_age_max=vpc_ages[1],
                proportion_of_females=demo.proportion_of_females,
            ))
    return tuple(scenarios)


@dataclass(frozen=True)
class StageCoverage:
    """What one stage simulates under a MAP, and why it is skipped when there is nothing to simulate."""
    stage: str
    kind: str                           # "fit" | "validate" | "readiness"
    studies: tuple[str, ...]
    skip_reason: str | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)


def stage_coverage(map_doc: MapDocument, stage: str) -> StageCoverage:
    """The studies `stage` simulates under this MAP; a stage with none is skipped with its documented reason.

    For S5 the notes also name every external study that is *not* judged there — flagged studies validate their
    S6 application (rule 4) — so the record shows each study's fate, not just the ones that ran."""
    kind = ("validate" if stage in VALIDATION_STAGES else "fit" if stage in TRAINING_STAGES
            else "predict" if stage == "S6" else "report" if stage == "S7" else "readiness")
    # S6 predicts from the internal studies' simulations (the final CPF); S7 packages whatever the campaign made.
    source = "S4" if stage == "S6" else stage
    studies = tuple(dict.fromkeys(s.study_id for s in map_doc.scenarios if s.stage == source))
    notes: list[str] = []
    if stage == "S5":
        judged = set(studies)
        for row in map_doc.studies:
            if row.study_id in judged:
                continue
            if row.assignment == Assignment.EXTERNAL.value:
                notes.append(f"{row.study_id} ({row.study_class}) validates the planned {row.study_class} application "
                             "in S6, not S5 (MS-01 §3.3 rule 4)")
            elif row.assignment == Assignment.SUPPORTIVE.value:
                notes.append(f"{row.study_id} ({row.study_class}) is supportive context only; not simulated")
            elif row.assignment == Assignment.SELECTION.value:
                notes.append(f"{row.study_id} ({row.study_class}) is a selection study but not a core class: it is not "
                             "simulated in S5 and chooses nothing (FS-23)")
    skip = _SKIP_REASON.get(stage) if kind in ("fit", "validate", "predict") and not studies else None
    if skip is None and kind in ("fit", "validate") and studies and map_doc.model_system_sha256:
        gated_studies = {s.study_id for s in map_doc.scenarios if s.stage == source and s.gated}
        if not gated_studies:
            # a model system whose studies here all measure an analyte this stage does not judge (a metabolite at a
            # parent stage, a mass sum): reported beside the gate, so nothing judges or fits this stage (MS-01 §6.5)
            skip = (f"no study of this stage measures an analyte it judges: {', '.join(studies)} measure other analytes "
                    "of the model system, reported beside the gate (MS-01 §6.5)")
    return StageCoverage(stage=stage, kind=kind, studies=studies, skip_reason=skip, notes=tuple(notes))


def _system_scenarios(scenarios: tuple[MapScenario, ...], system: ModelSystem | None, fitted: str) -> tuple[MapScenario, ...]:
    """Each scenario of a model system names its analyte's output path and whether its stage gates it (MS-01 v1.3
    §6.5, `pbpk_domain.system.gated`). A metabolite study that trains a parent stage (where it is reported) is also
    planned at SM, where it is gated and fitted."""
    if system is None:
        return scenarios
    from pbpk_domain.system import gated

    out, metabolite = [], []
    for s in scenarios:
        placed = s.model_copy(update={
            "analyte_output": system.analytes[s.analyte].output_path if s.analyte in system.analytes else None,
            "gated": gated(system, s.analyte, fitted, s.stage)})
        out.append(placed)
        if s.stage in FIT_STAGES and not placed.gated and gated(system, s.analyte, fitted, METABOLITE_STAGE):
            metabolite.append(placed.model_copy(update={"stage": METABOLITE_STAGE, "gated": True}))
    return (*out, *metabolite)


def generate_map(
    *,
    compound: str,
    cpf: CPF,
    studies: list[StudyRecord],
    split: SplitResult,
    objective: str,
    context_of_use: str,
    food_effect_in_question: bool,
    model_risk: Rating,
    engine_image_digest: str,
    software_versions: dict[str, str],
    seed: int = 1,
    campaign_budget_seconds: int = 3600,
    diagnostics_ruleset_version: str | None = None,
    meal_template: str = "Meal: High-fat breakfast (Human)",
    sampling_end_h: Mapping[str, float] | None = None,
    system: ModelSystem | None = None,
    applications: tuple[MapApplication, ...] = (),
    internal_target_pe: float | None = None,
    grades: Mapping[str, str] | None = None,
    risk_assessment: MapRiskAssessment | None = None,
) -> MapDocument:
    """Produce the MAP (version 1, DRAFT) from the standard and the campaign's inputs (MS-01 §9).

    ``sampling_end_h`` maps a study to its last observed time (hours) so each simulation covers the whole
    sampled window. ``grades`` maps a CPF id to its source's evidence grade (A–D), recorded in the parameter table.
    ``risk_assessment`` is the ICH M15 assessment behind ``model_risk``, as Start recorded it."""
    if diagnostics_ruleset_version is None:
        from pbpk_domain.diagnostics import diag_ruleset_version

        diagnostics_ruleset_version = diag_ruleset_version()
    parameters = map_parameters(cpf, grades)
    study_rows = tuple(
        MapStudy(study_id=s.study_id, study_class=s.study_class.value, score=round(s.score, 3), assignment=s.assignment.value)
        for s in split.splits
    )
    scenarios = _system_scenarios(_scenarios(studies, split, meal_template=meal_template, cpf=cpf,
                                             sampling_end_h=sampling_end_h), system, cpf.compound)
    # SM is planned only when a metabolite study trains it (MS-01 v1.3 §6.5); a single compound's plan is unchanged
    with_sm = any(sc.stage == METABOLITE_STAGE for sc in scenarios)
    fractions = ({**{k: v * (1 - SM_BUDGET_FRACTION) for k, v in BUDGET_FRACTION.items()},
                  METABOLITE_STAGE: SM_BUDGET_FRACTION} if with_sm else BUDGET_FRACTION)
    stage_plan = tuple(
        MapStagePlan(
            stage=stage, budget_seconds=round(campaign_budget_seconds * fractions[stage]),
            fit_candidates=plan["fit_candidates"], branches=plan["branches"], max_rounds=plan["max_rounds"],
        )
        for stage, plan in STAGE_PLAN.items() if stage != METABOLITE_STAGE or with_sm
    )
    return MapDocument(
        compound=compound,
        objective=objective,
        context_of_use=context_of_use,
        food_effect_in_question=food_effect_in_question,
        model_risk=model_risk,
        cpf_parameters=parameters,
        studies=study_rows,
        split_rationale=split.rationale,
        split_limitations=split.limitations,
        stage_plan=stage_plan,
        scenarios=scenarios,
        model_system_sha256=system.sha256 if system is not None else None,
        applications=tuple(applications),
        risk_assessment=risk_assessment,
        fit_groups=map_fit_groups(cpf),
        diagnostics_ruleset_version=diagnostics_ruleset_version,
        acceptance=_acceptance(model_risk, internal_target_pe),
        engine_image_digest=engine_image_digest,
        software_versions=dict(software_versions),
        seeds={"campaign": seed},
    )
