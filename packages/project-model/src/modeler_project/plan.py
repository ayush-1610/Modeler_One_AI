"""P5 · the model plan (plan §11, review layer L3; T-50): who trains, who validates, what is fitted, and why.

The **default** is computed by code exactly as the MAP is generated today: the MS-01 §3.3 split (`split_studies`), the
stage each internal study trains (`training_stages`, the MAP's own rule), the stage plan, fit candidates and budgets
(`generate_map`). Agent **A5** drafts a rationale for every assignment and may propose departures, each with a reason;
proposals wait for a person (the diff). A person's change is **userLocked**: a later default recomputation or agent pass
never overwrites it. Every change is checked by the **live validator** (MS-01 rules); the plan can be signed only with
no error and every warning acknowledged with a reason. On signature the MAP is generated deterministically from the
plan: its assignments become the split, its fit choices the CPF's fit policies, its changes and reasons go into the
MAP's rationale and limitations. Every other MS-01 fit candidate gets MS-01 §2.2's default bounds as its fit policy, so
the diagnosis may fit it at its stages (D-37), unless a person holds it fixed. With no change, the MAP equals
`generate_map` on the default split and that campaign CPF.

A study's **role** on the D3 canvas: ``S1`` / ``S2`` / ``S3`` (trains that stage, INTERNAL; re-simulated in S4), ``S5``
(external validation, EXTERNAL), ``S6`` (verifies a planned application: DDI, PGx, special population, preclinical;
EXTERNAL), ``SELECTION`` (held out, but chooses between tied model alternatives: judged in S5 apart from final
validation, design §5 decisions 8 and 12, FS-23), ``SUPPORTIVE`` (context only).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_project.artifacts import ArtifactKind, ArtifactVersion
from modeler_project.brief import (
    APPLICATIONS,
    DEFAULT_INTERNAL_TARGET_PE,
    FieldStatus,
    ProjectBrief,
    rating_disagreements,
)
from modeler_project.estimation import Ceiling, KidneyRead, ceiling_for, fit_findings, ms01_default, plan_ceiling
from modeler_project.estimation import rule as bounds_rule
from modeler_project.profile_landing import landing_limitations
from modeler_project.slot_readiness import meal_default_lines, project_slots
from modeler_project.workspace import Workspace
from pbpk_domain.acceptance import loosest_internal_target
from pbpk_domain.campaign.map import (
    BUDGET_FRACTION,
    FIT_STAGES,
    S2_ELIMINATION,
    S5_CLASSES,
    STAGE_PLAN,
    MapApplication,
    MapDocument,
    MapRiskAssessment,
    generate_map,
    training_stages,
)
from pbpk_domain.campaign.split import (
    FLAGGED_CLASSES,
    Assignment,
    FoodState,
    QuestionOfInterest,
    SplitResult,
    StudyClass,
    StudyRecord,
    StudySplit,
    split_studies,
)
from pbpk_domain.cpf.models import CPF, FitGroup, FitPolicy, ParameterRecord, ParameterStatus, Scale
from pbpk_domain.data_origin import REAL_ORIGINS
from pbpk_domain.fit_spec import resolve_fit_ids
from pbpk_domain.m15 import Rating
from pbpk_domain.slots.gate import SlotGate

if TYPE_CHECKING:
    from modeler_project.room_basis import RoomBasis

MAIN = "main"
Role = Literal["S1", "S2", "S3", "S5", "S6", "SELECTION", "SUPPORTIVE"]
ROLES: tuple[str, ...] = ("S1", "S2", "S3", "S5", "S6", "SELECTION", "SUPPORTIVE")
TRAINING = ("S1", "S2", "S3")
_ASSIGNMENT = {"S1": Assignment.INTERNAL, "S2": Assignment.INTERNAL, "S3": Assignment.INTERNAL,
               "S5": Assignment.EXTERNAL, "S6": Assignment.EXTERNAL, "SELECTION": Assignment.SELECTION,
               "SUPPORTIVE": Assignment.SUPPORTIVE}
ENGINE_DIGEST = "sha256:" + "0" * 64
# The campaign's time budget when the person sets none. MS-01's fractions split it across the stages (`generate_map`);
# 8 h gives every fit stage at least the 30 min a stage had before the MAP's budgets were honoured (S3, the smallest
# share at 7 %, gets 34 min; a fit keeps 15 min of that in reserve). A maximum: a stage ends when it passes.
DEFAULT_CAMPAIGN_BUDGET_S = 8 * 3600
# What a fit keeps of its stage's time for the validation runs, the report and a margin
# (`modeler_contracts.runs.FitRoundRequest.reserved_seconds`; equal by test_run_integrity.py).
FIT_RESERVE_S = 900


class PlanError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


# The plan's stored content is always dumped whole (`to_content`), so in the API contract (phase 9b) a field with a
# default is still always present: the answer schema marks it required.
_CONTENT = ConfigDict(frozen=True, extra="forbid", json_schema_serialization_defaults_required=True)


class Placement(BaseModel):
    model_config = _CONTENT

    role: Role
    by: str = "default"              # default | agent:<run> | a person's user id
    userLocked: bool = False
    reason: str = ""
    at: datetime | None = None


class FitChoice(BaseModel):
    model_config = _CONTENT

    stages: tuple[str, ...]
    lower: float
    upper: float
    scale: Literal["linear", "log"] = "linear"
    by: str
    userLocked: bool = True
    reason: str = Field(min_length=1)


class FitGroupChoice(BaseModel):
    """Estimated parameters a person fits as one, through one factor (PI-4 B2): each at f x its start value, so their
    split is kept. Why (``reason``) and where the split comes from (``split_source``, e.g. the in vitro fractions
    metabolised and their reference) are required; both are signed with the MAP."""

    model_config = _CONTENT

    members: tuple[str, ...] = Field(min_length=2)
    lower: float = 0.1
    upper: float = 10.0
    scale: Literal["linear", "log"] = "log"
    reason: str = Field(min_length=1)
    split_source: str = Field(min_length=1)
    by: str


class Hold(BaseModel):
    """An MS-01 fit candidate a person keeps fixed: the diagnosis does not fit it within MS-01's default (D-37)."""

    model_config = _CONTENT

    by: str
    reason: str = Field(min_length=1)


class Proposal(BaseModel):
    """An A5 departure from the plan, shown in the diff until a person accepts or rejects it."""

    model_config = _CONTENT

    id: str
    kind: Literal["role", "fit"]
    target: str                       # study id, or parameter id
    value: dict[str, Any]             # {"role": …} or a FitChoice without by/userLocked
    reason: str
    by: str
    status: Literal["PENDING", "ACCEPTED", "REJECTED"] = "PENDING"
    decided_by: str | None = None
    decision_reason: str = ""


class Structure(BaseModel):
    model_config = _CONTENT

    objective: str = "Predict exposure for the question of interest"
    context_of_use: str = "Model-informed decision"
    # ICH M15 model risk: set from the brief or by a person, never assumed (an unset tier blocks the signature)
    model_risk: Literal["low", "medium", "high"] | None = None
    campaign_budget_seconds: int = Field(DEFAULT_CAMPAIGN_BUDGET_S, ge=600, le=48 * 3600)
    food_effect_in_question: bool = False
    measured_fed_solubility: bool = False
    planned_applications: tuple[str, ...] = ()   # flagged classes with a planned S6 application (MS-01 rule 4)
    applications: tuple[MapApplication, ...] = ()  # the analysis templates S6 runs (T-31), with the person's inputs
    application_codes: tuple[str, ...] = ()        # the brief's applications (APP-xx), each said to run or not (R4c)
    # the assumptions the brief states (map row p1-assump): limitations of the analysis, named in the MAP
    assumptions: tuple[str, ...] = ()
    # a stricter project target than the tier, |prediction error| at most this % (MS-01 §8; brief
    # acceptance.internal_target_pe). The MAP records it, and the verdicts apply it to the internal groups (R4d)
    internal_target_pe: float | None = Field(default=None, gt=0, lt=100)
    # a person said there is no internal target (the brief's NOT_APPLICABLE): the default does not apply
    no_internal_target: bool = False
    # S2 may also fit elimination (`S2_ELIMINATION`; T1c, the owner's decision 2026-12-06): None follows the default (on
    # when no study trains S1, so nothing there identifies clearance); a person sets it, with a reason, for calibration
    s2_elimination: bool | None = None
    # the ICH M15 assessment behind the tier, as Start recorded it: the MAP carries it under its hash (2026-11-02)
    risk_assessment: MapRiskAssessment | None = None
    # what the Data room's send rested on (plan 2026-11-24 §7, phase 4; `room_basis`), read again at each rebase: the
    # brief's codes for the room's applications; whether the plan took them (the brief's were not set by a person); each
    # sent arm's use in the room's plan (calibration, verification) by its study id; the MAP's limitations from the room
    room_applications: tuple[str, ...] = ()
    applications_from_room: bool = False
    room_roles: dict[str, str] = Field(default_factory=dict)
    room_limitations: tuple[str, ...] = ()
    locked: tuple[str, ...] = ()                  # structure keys a person set (userLocked)
    reasons: dict[str, str] = Field(default_factory=dict)


class StudyView(BaseModel):
    """What the plan knows about a study (from the P4 catalog): enough to plan and validate, no observed values."""

    model_config = _CONTENT

    study_id: str
    study_class: str
    score: float
    route: str
    dose_mg: float
    formulation: str
    food_state: str
    design: str
    n: int
    origin: str
    evaluable: bool
    kind: str = "profile"
    purpose: str = ""
    default_role: Role
    new: bool = False


class Deviation(BaseModel):
    """A change to the plan after its MAP was signed (D-14, ICH M15 §4.2): it applies to campaigns only once the MIDD
    lead signs it, which makes a new MAP version superseding the signed one."""

    model_config = _CONTENT

    kind: str                         # role | fit | fit removed | unlock | structure | acknowledged | proposal
    target: str
    change: str                       # what changed, in words ("S2 → S5", "fitted in S1 [0.1, 10]")
    reason: str
    by: str
    at: datetime
    against_map: int                  # the signed MAP version it deviates from
    signature_id: str | None = None   # set when signed
    signed_map: int | None = None     # the MAP version that carries it


class ModelPlan(BaseModel):
    model_config = _CONTENT

    schema_id: str = Field(default="model-plan/1", alias="schema")
    compound: str
    studies: tuple[StudyView, ...]
    placements: dict[str, Placement]
    fits: dict[str, FitChoice] = Field(default_factory=dict)
    held_fixed: dict[str, Hold] = Field(default_factory=dict)  # MS-01 candidates a person keeps fixed (D-37)
    fit_groups: dict[str, FitGroupChoice] = Field(default_factory=dict)  # estimated parameters fitted as one (PI-4 B2)
    structure: Structure = Field(default_factory=Structure)
    default_rationale: tuple[str, ...] = ()
    default_limitations: tuple[str, ...] = ()
    rationale: dict[str, str] = Field(default_factory=dict)      # target -> A5's (or a person's) explanation
    proposals: tuple[Proposal, ...] = ()
    acknowledged: dict[str, str] = Field(default_factory=dict)   # violation id -> the person's reason
    layout: dict[str, dict[str, float]] = Field(default_factory=dict)  # canvas positions: a view, not the record
    fit_candidates: dict[str, tuple[str, ...]] = Field(default_factory=dict)  # stage -> concrete CPF ids (MS-01 §4)
    # the CPF ids of S2's elimination tokens (`S2_ELIMINATION`, T1c): in S2's candidates while `s2_elimination` holds for
    # the plan's current placements (`with_s2_elimination`)
    s2_elimination_ids: tuple[str, ...] = ()
    budgets: dict[str, int] = Field(default_factory=dict)
    deviations: tuple[Deviation, ...] = ()   # changes after the MAP was signed (D-14), pending until signed
    # the simulated individuals' kidneys PK-Sim read for this plan (T37): the GFR fraction's ceiling; dropped on a rebase
    kidney: KidneyRead | None = None

    def pending_deviations(self) -> tuple[Deviation, ...]:
        return tuple(d for d in self.deviations if d.signature_id is None)

    def to_content(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)

    @classmethod
    def from_content(cls, content: dict[str, Any]) -> ModelPlan:
        return cls.model_validate(content)

    def study(self, study_id: str) -> StudyView:
        found = next((s for s in self.studies if s.study_id == study_id), None)
        if found is None:
            raise PlanError(f"no study {study_id} in the plan")
        return found


# The brief's applications whose analysis template S6 runs: the plan starts each with no inputs, and the validator
# names every one the person still has to give (T-31; a never-defaulted input is never filled in).
_RUNNABLE_TEMPLATES = {"APP-14": "vbe-crossover"}
# Which flagged study class verifies which application of the brief (MS-01 §3.3 rule 4: planned applications).
_APPLICATION_CLASSES = {"APP-03": "DDI", "APP-04": "DDI", "APP-13": "DDI", "APP-05": "PGX", "APP-06": "SPECIAL",
                        "APP-07": "SPECIAL", "APP-08": "SPECIAL", "APP-09": "SPECIAL", "APP-10": "SPECIAL",
                        "APP-02": "PRECLINICAL"}


# What the campaign does with each of the brief's applications (redesign §3.3 "Other applications"): a statement of what
# the code runs, not a science rule. `runs`: an analysis template S6 runs; `campaign`: the stages themselves answer it;
# `partial` and `not_supported`: said at signing (a warning acknowledged into the MAP's limitations, owner 2026-10-19).
APPLICATION_SUPPORT: dict[str, tuple[str, str]] = {
    "APP-01": ("campaign", "S0–S5 build, fit and validate the model; S7 reports it"),
    "APP-02": ("not_supported", "no stage translates preclinical data to a first-in-human dose"),
    "APP-03": ("not_supported", "S6 runs no DDI template yet (ddi-cyp3a4-victim is a draft no stage runs)"),
    "APP-04": ("not_supported", "S6 runs no transporter DDI template yet"),
    "APP-05": ("not_supported", "S6 simulates no genotype other than the studies' own"),
    "APP-06": ("not_supported", "S6 simulates no population other than the studies' own"),
    "APP-07": ("not_supported", "S6 simulates no population other than the studies' own"),
    "APP-08": ("not_supported", "S6 simulates no population other than the studies' own"),
    "APP-09": ("not_supported", "S6 simulates no population other than the studies' own"),
    "APP-10": ("not_supported", "S6 simulates no population other than the studies' own"),
    "APP-11": ("campaign", "S2 and S3 fit absorption and the formulations"),
    "APP-12": ("partial", "fed studies are judged at S5 as their own group; the S3 fed fit has no engine path yet"),
    "APP-13": ("not_supported", "S6 runs no pH-dependent DDI template yet"),
    "APP-14": ("runs", "S6 runs the vbe-crossover template once its inputs are given"),
    "APP-15": ("not_supported", "S6 reports plasma AUC and Cmax only"),
    "APP-16": ("not_supported", "the builder makes small-molecule models only"),
    "APP-17": ("not_supported", "the campaign has no PD model"),
    "APP-18": ("not_supported", "S6 does not simulate the brief's prediction regimens yet"),
    "APP-19": ("not_supported", "no chemical risk template exists"),
}


def application_label(code: str) -> str:
    """The brief's label of an application code (``APP-12 food effect``), or the code."""
    return next((label for label in APPLICATIONS if label.split(" ", 1)[0] == code), code)


def applications(brief: ProjectBrief | None) -> set[str]:
    """The brief's application codes (``APP-12``), from its labels (``APP-12 food effect``)."""
    return {str(a).split(" ", 1)[0] for a in ((brief.value("qoi.applications") if brief else None) or [])}


# a person's word on the brief's applications (a value, or "not applicable"): the room's are then not taken
_PERSON_SET = (FieldStatus.ENTERED, FieldStatus.EDITED, FieldStatus.CONFIRMED, FieldStatus.NOT_APPLICABLE)


def effective_applications(brief: ProjectBrief | None, room: RoomBasis | None = None) -> tuple[set[str], bool]:
    """The application codes the plan follows, and whether the Data room's were taken (R2, plan 2026-11-24 §7): the
    brief's; and, unless a person set the brief's (or marked them not applicable), those of the room's confirmed question
    card too, so its food effect reaches MS-01's split (no fed study fitted) without being typed again on Start."""
    apps = applications(brief)
    if room is None or not room.confirmed:
        return apps, False
    if brief is not None and brief.get("qoi.applications").status in _PERSON_SET:
        return apps, False
    return apps | set(room.codes), True


def project_slot_gate(cpf: CPF, rows: list[dict[str, Any]], codes: Iterable[str], products: Iterable[str] = ()) -> SlotGate:
    """The slot gate (T11) for a project whose studies are `rows` and whose applications are `codes`: the routes are the
    studies', else the room's products' (`products`), else every route's; the questions the applications'. The one
    answer the room's slot map shows too (`slot_readiness.project_slots`, T51)."""
    return project_slots(cpf, rows, codes, products=tuple(products)).gate


def slot_limitations(plan: ModelPlan, cpf: CPF, rows: list[dict[str, Any]]) -> tuple[str, ...]:
    """What the MAP names of the slots filled but listed (T11): each value taken from an assumption, each slot left to
    the snapshot builder's default, and each fed study given the default meal template (T51), so the person signing sees
    every value nobody chose."""
    gate = project_slot_gate(cpf, rows, plan.structure.application_codes)
    return tuple(f"Not chosen from the data: {text}" for text in (*(line.text for line in gate.listed),
                                                                    *meal_default_lines(rows)))


def room_limitations(room: RoomBasis | None) -> tuple[str, ...]:
    """What the MAP names from the Data room's send (plan 2026-11-24 §7, B6): each decision with its reason, each open
    required data request, the client's NCA values the data do not reproduce, and that the observed arithmetic means
    count a concentration below the LLOQ as 0."""
    if room is None or not room.confirmed or not room.full:
        return ()
    lines = []
    if room.source == "snapshot" and room.basis_sha256:
        lines.append("Data room: what the MAP takes from the Data room is what was sent, as its signed record holds it "
                     f"(basis sha256 {room.basis_sha256[:12]}); a change made in the room after it reaches the MAP only "
                     "with the next send")
    for d in room.decisions:
        if d.waiting:
            lines.append(f"Data room decision not made when the inputs were sent: {d.title}")
            continue
        if d.on_inputs:                  # D1: proposed to Inputs; the study record holds what a person confirmed there
            lines.append(f"Data room proposal, {d.title}: {d.chosen}, chosen on Inputs (the study record holds what was "
                         "confirmed or changed there)" + (f"; the room's reason: {d.why}" if d.why else ""))
            continue
        why = d.reason or (f"the room's suggestion: {d.why}" if d.suggested and d.why else "")
        lines.append(f"Data room decision, {d.title}: {d.chosen}" + (f" (by {d.by})" if d.by else "")
                     + (f"; {why}" if why else ""))
    for r in room.open_requests:
        if r.required:
            lines.append(f"Open data request {r.id} (Data room): {r.title}. {r.why}".rstrip())
    usually = [r.id for r in room.open_requests if not r.required]
    if usually:
        lines.append(f"Usually-needed data requests still open in the Data room: {', '.join(usually)}")
    for md in room.multiple_dose:
        lines.append("Data room: a study blinded until the MAP is signed (D-15) is not in the model: multiple-dose studies "
                     "are not sent yet" if md.blinded else f"Data room: study {md.study} is not in the model: {md.why}")
    lines += [f"The client's NCA (Data room), {line}" for line in room.nca_differ]
    lines += [f"Observed mean profiles (Data room), {line}" for line in room.blq]
    return tuple(lines)


def _target(value: Any) -> float | None:
    """The brief's internal target as a percentage (None unless a positive number below 100)."""
    try:
        target = float(value)
    except (TypeError, ValueError):
        return None
    return target if 0 < target < 100 else None


def risk_assessment(brief: ProjectBrief | None) -> MapRiskAssessment | None:
    """The ICH M15 assessment Start recorded (the owner's item 5 of 2026-11-02): the ratings, why each is what it is,
    why the tier, and each rating kept against the intake agent's suggestion. Only a person's word counts: an agent's
    draft no person confirmed reads as empty, as the brief's values do. None when Start has none of it yet."""
    if brief is None:
        return None
    text = lambda path: str(brief.value(path) or "")
    kept = tuple(f"{d.dimension} rated {d.rating}; the intake agent suggested {d.suggested}; "
                 + (f"kept because {d.reason}" if d.settled else "not settled at Start")
                 for d in rating_disagreements(brief))
    assessment = MapRiskAssessment(influence=brief.value("m15.influence_rating"), influence_why=text("m15.influence"),
                                   consequence=brief.value("m15.consequence_rating"), consequence_why=text("m15.consequence"),
                                   tier_justification=text("m15.risk_justification"), kept_against_suggestion=kept)
    return assessment if assessment != MapRiskAssessment() else None


TargetSource = Literal["set", "default", "none"]


def applied_internal_target(structure: Structure) -> tuple[float | None, TargetSource]:
    """The internal target the plan applies (MS-01 §8), and where it comes from: one a person set (on Start, or on the
    plan) or a document stated; none when a person said there is none (on Start, or by emptying it on the plan);
    otherwise the default, 10 % (the owner, 2026-11-06: "apply the 10 % target automatically without saving";
    UNVERIFIED, not reviewed by an SME), never looser than the tier. With no tier there is none: it is never assumed."""
    if structure.internal_target_pe is not None:
        return structure.internal_target_pe, "set"
    if "internal_target_pe" in structure.locked or structure.no_internal_target or structure.model_risk is None:
        return None, "none"
    return min(DEFAULT_INTERNAL_TARGET_PE, loosest_internal_target(structure.model_risk)), "default"


def structure_from_brief(brief: ProjectBrief | None, *, measured_fed_solubility: bool = False,
                         room: RoomBasis | None = None) -> Structure:
    """The plan's structure as the brief states it (each a default a person may change with a reason), with what the
    Data room's send rested on (`room_basis`): its applications where the brief has none a person set, its plan roles
    and its limitations."""
    apps, from_room = effective_applications(brief, room)
    sent = room if room is not None and room.confirmed else None
    tier = brief.value("acceptance.tier") if brief else None
    target = brief.value("acceptance.internal_target_pe") if brief else None
    none = bool(brief) and brief.get("acceptance.internal_target_pe").status is FieldStatus.NOT_APPLICABLE
    return Structure(objective=str((brief.value("qoi.text") if brief else None) or Structure().objective),
                     context_of_use=str((brief.value("qoi.context_of_use") if brief else None) or Structure().context_of_use),
                     model_risk=tier if tier in ("low", "medium", "high") else None,
                     food_effect_in_question="APP-12" in apps, measured_fed_solubility=measured_fed_solubility,
                     planned_applications=tuple(sorted({_APPLICATION_CLASSES[a] for a in apps if a in _APPLICATION_CLASSES})),
                     applications=tuple(MapApplication.pinned(_RUNNABLE_TEMPLATES[a]) for a in sorted(apps)
                                        if a in _RUNNABLE_TEMPLATES),
                     application_codes=tuple(sorted(apps)),
                     assumptions=tuple(str(a) for a in ((brief.value("notes.assumptions") if brief else None) or ())),
                     internal_target_pe=_target(target), no_internal_target=none, risk_assessment=risk_assessment(brief),
                     room_applications=sent.codes if sent else (), applications_from_room=from_room,
                     room_roles={a.study_id: a.plan_role for a in sent.arms if a.plan_role in ("calibration", "verification")}
                     if sent else {}, room_limitations=room_limitations(sent))


def map_limitations(plan: ModelPlan, violations: list[Violation]) -> tuple[str, ...]:
    """The limitations the MAP names (ICH M15 credibility, redesign §3.3): the MS-01 split's own and each healthy adult
    default (`default_limitations`), the assumptions the brief states, and every warning a person accepted, with why."""
    accepted = [f"{v.message} — acknowledged: {v.acknowledged}" for v in violations
                if v.severity == "warning" and v.acknowledged]
    return (*plan.default_limitations, *(f"Assumption stated in the brief: {a}" for a in plan.structure.assumptions),
            *plan.structure.room_limitations, *s2_elimination_limitation(plan), *accepted)


def keep_locked(previous: Structure, fresh: Structure) -> Structure:
    """`fresh` (read again from the brief) with every key a person set in `previous` kept, with its reason. So a brief
    edit reaches the plan and the MAP on the next rebase, and a person's choice is never overwritten."""
    kept = {key: getattr(previous, key) for key in previous.locked}
    return fresh.model_copy(update={**kept, "locked": previous.locked, "reasons": previous.reasons})


# --- the default (MS-01, exactly as generate_map) --------------------------------------------------------------


def _records(rows: list[dict[str, Any]]) -> list[StudyRecord]:
    fields = set(StudyRecord.model_fields)
    return [StudyRecord.model_validate({k: v for k, v in r.items() if k in fields}) for r in rows]


def _question(structure: Structure) -> QuestionOfInterest:
    return QuestionOfInterest(food_effect=structure.food_effect_in_question,
                              measured_fed_solubility=structure.measured_fed_solubility,
                              planned_applications=frozenset(StudyClass(c) for c in structure.planned_applications))


def _role(split_row: StudySplit, train: dict[str, str | None]) -> Role:
    if split_row.assignment is Assignment.INTERNAL:
        return train.get(split_row.study_id) or "SUPPORTIVE"  # type: ignore[return-value]
    if split_row.assignment is Assignment.EXTERNAL:
        return "S5" if split_row.study_class in S5_CLASSES else "S6"
    if split_row.assignment is Assignment.SELECTION:
        return "SELECTION"
    return "SUPPORTIVE"


def _sampling_end_h(rows: list[dict[str, Any]]) -> dict[str, float]:
    hours = {"min": 1 / 60, "h": 1.0, "day": 24.0}
    return {r["study_id"]: max(r["profile"]["times"]) * hours[r["profile"]["time_unit"]]
            for r in rows if r.get("profile") and r["profile"]["time_unit"] in hours}


def default_map(cpf: CPF, rows: list[dict[str, Any]], structure: Structure, *,
                split: SplitResult | None = None, internal_target_pe: float | None = None,
                grades: Mapping[str, str] | None = None) -> tuple[MapDocument, SplitResult]:
    """The MAP exactly as `generate_map` makes it (the split computed by MS-01 unless one is given), with the
    structure's campaign budget split across the stages. An unset model risk drafts at medium only to compute the
    default split, which the tier does not change; `map_from_plan` refuses to sign without one, and passes the
    internal target once the validator has checked it against the tier, and each value's source grade (PI-2b)."""
    records = _records(rows)
    split = split or split_studies(records, _question(structure))
    doc = generate_map(compound=cpf.compound, cpf=cpf, studies=records, split=split, objective=structure.objective,
                       context_of_use=structure.context_of_use, food_effect_in_question=structure.food_effect_in_question,
                       model_risk=Rating(structure.model_risk or "medium"), engine_image_digest=ENGINE_DIGEST,
                       software_versions={"ospsuite": "12.4.4"}, sampling_end_h=_sampling_end_h(rows),
                       campaign_budget_seconds=structure.campaign_budget_seconds, applications=structure.applications,
                       internal_target_pe=internal_target_pe, grades=grades, risk_assessment=structure.risk_assessment)
    return doc, split


def _calculated(record: ParameterRecord | None) -> bool:
    """A value PK-Sim calculates (DERIVED, no value of ours: T1a): fittable from the value PK-Sim calculates."""
    return record is not None and record.status is ParameterStatus.DERIVED and record.value is None


def s2_elimination(structure: Structure, roles: Iterable[str]) -> bool:
    """Whether S2 may also fit elimination (T1c): the person's choice, else on when no study trains S1."""
    return structure.s2_elimination if structure.s2_elimination is not None else "S1" not in set(roles)


def s2_elimination_limitation(plan: ModelPlan) -> tuple[str, ...]:
    """What the MAP says of S2 and elimination when it departs from MS-01's S2 (absorption only) or when no study
    trains S1: S2 may also fit clearance, or a person kept it from doing so; with why."""
    roles = [p.role for p in plan.placements.values()]
    if "S2" not in roles:
        return ()   # no study trains S2: it does not run
    no_iv = "S1" not in set(roles)
    chosen = plan.structure.s2_elimination
    why = plan.structure.reasons.get("s2_elimination", "")
    tokens = ", ".join(S2_ELIMINATION)
    if s2_elimination(plan.structure, roles):
        because = (f"chosen by a person: {why}" if chosen is not None else
                   "no IV study trains S1, so nothing there identifies clearance (oral data alone give CL/F); a person "
                   "may switch it off")
        return (f"S2 may also fit elimination ({tokens}) as well as absorption: {because}",)
    if no_iv and chosen is False:
        return (f"S2 fits no elimination although no IV study trains S1, chosen by a person: {why}",)
    return ()


def with_s2_elimination(plan: ModelPlan) -> ModelPlan:
    """S2's candidates with its elimination ids exactly while the switch holds for the current placements and structure
    (T1c): a person moving the only IV study out of S1, or setting the switch, changes what S2 may fit at once."""
    roles = [p.role for p in plan.placements.values()]
    base = tuple(i for i in plan.fit_candidates.get("S2", ()) if i not in plan.s2_elimination_ids)
    s2 = (*base, *plan.s2_elimination_ids) if s2_elimination(plan.structure, roles) else base
    return plan if s2 == plan.fit_candidates.get("S2", ()) else \
        plan.model_copy(update={"fit_candidates": {**plan.fit_candidates, "S2": s2}})


def _candidates(cpf: CPF, elimination: bool = False) -> dict[str, tuple[str, ...]]:
    """Per fit stage, the concrete CPF parameters MS-01 lets it fit (the stage plan's templated candidates), and S2's
    elimination ones where the plan allows them (`s2_elimination`)."""
    out = {}
    for stage in FIT_STAGES:
        targets = (*STAGE_PLAN[stage]["fit_candidates"], *(S2_ELIMINATION if stage == "S2" and elimination else ()))
        ids = [cid for target in targets for cid in resolve_fit_ids(cpf, target)]
        out[stage] = tuple(dict.fromkeys(i for i in ids if isinstance(cpf.get(i).value, int | float) or _calculated(cpf.get(i))))
    return out


def default_individuals(rows: list[dict[str, Any]]) -> tuple[str, ...]:
    """A limitation for each study a person chose to simulate with the healthy adult default (D-29): the MAP names it,
    so the report does too."""
    from pbpk_domain.campaign.split import DEFAULT_DEMOGRAPHICS as d

    who = f"{d.population}, {d.sex.value.lower()}, {d.age_years:g} years"
    return tuple(f"{r['study_id']}: demographics not reported; simulated with the healthy adult default ({who}), chosen "
                 "by a person (D-29)" for r in rows if r.get("demographics_choice") == "healthy_adult_default")


def sex_share_limitations(rows: list[dict[str, Any]]) -> tuple[str, ...]:
    """A limitation for each study whose record states no share of women: its population runs (VPC, virtual BE) are all its
    individual's sex, as before the share was carried (owner decision (ii), 2026-12-09; UNVERIFIED). A study simulated
    with its published individual is not one."""
    from pbpk_domain.campaign.split import DEFAULT_DEMOGRAPHICS

    out = []
    for r in rows:
        demo = r.get("demographics") or {}
        if r.get("published_individual") or demo.get("proportion_of_females") is not None:
            continue
        if not demo and r.get("demographics_choice") != "healthy_adult_default":
            continue                   # no individual yet: Inputs asks for it (D-29), the share with it
        sex = str(demo.get("sex") or DEFAULT_DEMOGRAPHICS.sex.value).lower()
        out.append(f"{r['study_id']}: sex split not on the study record: its population runs (VPC, virtual BE) are all "
                   f"{sex}")
    return tuple(out)


def build_default(cpf: CPF, rows: list[dict[str, Any]], structure: Structure) -> ModelPlan:
    map_doc, split = default_map(cpf, rows, structure)
    train = training_stages(_records(rows), split, cpf)
    by_id = {r["study_id"]: r for r in rows}
    studies, placements = [], {}
    for s in split.splits:
        r = by_id[s.study_id]
        role = _role(s, train)
        studies.append(StudyView(study_id=s.study_id, study_class=s.study_class.value, score=round(s.score, 3),
                                 route=str(r["route"]), dose_mg=float(r["dose_mg"]), formulation=str(r.get("formulation", "")),
                                 food_state=str(r.get("food_state", "fasted")), design=str(r.get("design", "SD")), n=int(r["n"]),
                                 origin=str(r.get("origin") or "UNRECORDED"), evaluable=bool(r.get("evaluable", "profile" in r)),
                                 kind="profile" if r.get("profile") else "pk_parameters", purpose=str(r.get("purpose", "")),
                                 default_role=role))
        placements[s.study_id] = Placement(role=role)
    base, with_elimination = _candidates(cpf), _candidates(cpf, elimination=True)
    extra = tuple(i for i in with_elimination["S2"] if i not in base["S2"])
    return with_s2_elimination(ModelPlan(
        compound=cpf.compound, studies=tuple(studies), placements=placements, structure=structure,
        default_rationale=split.rationale,
        default_limitations=(*split.limitations, *default_individuals(rows), *sex_share_limitations(rows),
                             *landing_limitations(rows)),
        fit_candidates=base, s2_elimination_ids=extra, budgets={p.stage: p.budget_seconds for p in map_doc.stage_plan}))


def rebase(previous: ModelPlan | None, fresh: ModelPlan) -> ModelPlan:
    """Recompute on new inputs: the default follows the data, a person's (userLocked) choices are kept, agent
    rationales and pending proposals for studies that still exist are kept, studies new since `previous` are marked."""
    if previous is None:
        return fresh
    old_ids = {s.study_id for s in previous.studies}
    studies = tuple(s.model_copy(update={"new": s.study_id not in old_ids}) for s in fresh.studies)
    ids = {s.study_id for s in studies}
    placements = {sid: (previous.placements[sid] if sid in previous.placements and previous.placements[sid].userLocked else p)
                  for sid, p in fresh.placements.items()}
    candidates = {i for ids_ in fresh.fit_candidates.values() for i in ids_} | set(fresh.s2_elimination_ids)
    return with_s2_elimination(fresh.model_copy(update={
        "studies": studies, "placements": placements, "structure": keep_locked(previous.structure, fresh.structure),
        "fits": {k: v for k, v in previous.fits.items() if k in candidates or v.userLocked},
        "held_fixed": {k: v for k, v in previous.held_fixed.items() if k in candidates},
        "rationale": {k: v for k, v in previous.rationale.items() if k in ids or "." in k or k.startswith("structure")},
        "proposals": tuple(p for p in previous.proposals if p.target in ids or p.kind == "fit"),
        "acknowledged": previous.acknowledged, "layout": previous.layout,
    }))


# --- the live validator ----------------------------------------------------------------------------------------


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True, json_schema_serialization_defaults_required=True)

    id: str
    severity: Literal["error", "warning"]
    rule: str
    target: str
    message: str
    acknowledged: str | None = None


def _split_of(plan: ModelPlan) -> SplitResult:
    splits = tuple(StudySplit(study_id=s.study_id, study_class=StudyClass(s.study_class), score=s.score,
                              assignment=_ASSIGNMENT[plan.placements[s.study_id].role]) for s in plan.studies)
    return SplitResult(splits=splits, rationale=plan.default_rationale, limitations=plan.default_limitations)


def validate(plan: ModelPlan, cpf: CPF, rows: list[dict[str, Any]], *, exploratory: bool = False) -> list[Violation]:
    """Every MS-01 rule the canvas enforces (plan §11.4). Errors block the signature; warnings need an acknowledgment."""
    out: list[Violation] = []
    ceiling = gfr_ceiling(plan, cpf)

    def add(severity: str, rule: str, target: str, message: str) -> None:
        vid = f"{rule}:{target}"
        out.append(Violation(id=vid, severity=severity, rule=rule, target=target, message=message,  # type: ignore[arg-type]
                             acknowledged=plan.acknowledged.get(vid) if severity == "warning" else None))

    split = _split_of(plan)
    train = training_stages(_records(rows), split, cpf)
    for s in plan.studies:
        p = plan.placements[s.study_id]
        cls = StudyClass(s.study_class)
        if p.by not in ("default",) and not p.by.startswith("agent:") and not p.reason.strip():
            add("error", "reason", s.study_id, f"{s.study_id}: a manual move needs a reason")
        if p.role in TRAINING:
            if cls in FLAGGED_CLASSES:
                add("error", "rule-4", s.study_id, f"{s.study_id} is a {cls.value} study: MS-01 §3.3 rule 4 never lets it "
                                                   "train S1–S3; it verifies its application (S6) or is supportive")
            elif train.get(s.study_id) is None:
                add("error", "stage", s.study_id, f"{s.study_id} ({cls.value}) trains no stage under MS-01 (S1 IV, S2 fasted "
                                                  "oral, S3 fed / formulation); validate it in S5")
            elif train[s.study_id] != p.role:
                add("error", "stage", s.study_id, f"{s.study_id} ({cls.value}) trains {train[s.study_id]}, not {p.role}")
            if cls is StudyClass.PO_FED and plan.structure.food_effect_in_question:
                add("error", "rule-5", s.study_id, f"{s.study_id}: food effect is the question, so no fed study is fitted "
                                                   "(MS-01 §3.3 rule 5); validate it externally")
            if not s.evaluable:
                add("error", "profile", s.study_id, f"{s.study_id} has no concentration profile (PK parameters or individual "
                                                    "data only): it cannot train a profile fit")
        if p.role == "S6" and cls not in FLAGGED_CLASSES:
            add("error", "rule-4", s.study_id, f"{s.study_id} ({cls.value}) is a core study: it validates in S5, S6 verifies "
                                               "DDI / PGx / special-population / preclinical applications")
        if p.role == "S5" and cls not in S5_CLASSES:
            add("error", "rule-4", s.study_id, f"{s.study_id} ({cls.value}) validates its S6 application, not the base model")
        if p.role == "SELECTION" and cls not in S5_CLASSES:
            add("error", "selection", s.study_id, f"{s.study_id} ({cls.value}) is not a core study: a selection study is "
                                                  "simulated in S5 to choose between model alternatives")
        if p.role in ("S5", "SELECTION") and not s.evaluable:
            add("warning", "judged", s.study_id, f"{s.study_id} has no profile: the current campaign cannot judge it in S5")
        if p.role != "SUPPORTIVE" and s.origin not in {o.value for o in REAL_ORIGINS} and not exploratory:
            add("warning", "real-data", s.study_id, f"{s.study_id} is {s.origin.lower()} data: the S4/S5 evaluation judged on "
                                                    "it cannot be signed in this project (plan §9.4)")
    roles = {s.study_id: plan.placements[s.study_id].role for s in plan.studies}
    by_class = {c: [s for s in plan.studies if s.study_class == c.value] for c in StudyClass}
    if by_class[StudyClass.IV_SD] and not any(roles[s.study_id] == "S1" for s in by_class[StudyClass.IV_SD]):
        add("warning", "rule-1", "S1", "no IV study trains S1: distribution and clearance are identified from oral data, "
                                       "confounded with bioavailability (MS-01 decision tree §6.1)")
    fasted = by_class[StudyClass.PO_SOL_FASTED] + by_class[StudyClass.PO_IR_FASTED]
    if fasted and not any(roles[s.study_id] in ("S2", "S3") for s in fasted):
        add("warning", "rule-1", "S2", "no fasted oral study trains absorption: oral exposure is predicted, not fitted "
                                       "(MS-01 decision tree §6.2)")
    categories = (("fasted oral", lambda s: s.route == "oral" and s.food_state == FoodState.FASTED.value),
                  ("fed", lambda s: s.route == "oral" and s.food_state == FoodState.FED.value),
                  ("multiple-dose", lambda s: s.design.upper() == "MD"))
    for label, predicate in categories:
        members = [s for s in plan.studies if predicate(s)]
        # a study the campaign cannot judge (no profile) does not cover a category
        if len(members) >= 2 and not any(roles[s.study_id] == "S5" and s.evaluable for s in members):
            add("warning", "rule-3", label, f"no external {label} study: this category is not validated externally "
                                            "(MS-01 §3.3 rule 3)")
    selection = [sid for sid, r in roles.items() if r == "SELECTION"]
    # final validation of the base model is an evaluable S5 study; an S6 study verifies its application only
    if selection and not any(roles[s.study_id] == "S5" and s.evaluable for s in plan.studies):
        add("warning", "no-final-validation", "SELECTION",
            f"No study is left for final validation: every held-out study ({', '.join(selection)}) chooses between model "
            "alternatives (FS-23); the report says so")
    for pid, fit in plan.fits.items():
        record = cpf.get(pid)
        if record is None or not (isinstance(record.value, int | float) or _calculated(record)):
            add("error", "fit", pid, f"{pid}: not a numeric parameter of the CPF")
            continue
        if not set(fit.stages) <= set(FIT_STAGES):
            add("error", "fit", pid, f"{pid}: fitted only in S1–S3 (MS-01 §4), not {', '.join(fit.stages)}")
        if not fit.lower < fit.upper:
            add("error", "fit", pid, f"{pid}: the lower bound {fit.lower:g} is not below the upper bound {fit.upper:g}")
        elif record.value is not None and not fit.lower <= float(record.value) <= fit.upper:  # PK-Sim's calculated: no start of ours
            add("error", "fit", pid, f"{pid}: the start value {record.value:g} lies outside [{fit.lower:g}, {fit.upper:g}]")
        if fit.scale == "log" and fit.lower <= 0:
            add("error", "fit", pid, f"{pid}: a log-scaled fit needs a positive lower bound")
        for severity, rule, message in fit_findings(record, fit.lower, fit.upper, ceiling_for(pid, ceiling)):
            add(severity, rule, pid, message)
        off = [st for st in fit.stages if pid not in plan.fit_candidates.get(st, ())]
        if off:
            add("warning", "fit-candidate", pid, f"{pid} is not an MS-01 fit candidate at {', '.join(off)} (MS-01 §4 stage plan)")
        trained = [st for st in fit.stages if any(r == st for r in roles.values())]
        if not trained:
            add("warning", "fit-data", pid, f"{pid}: no study trains {', '.join(fit.stages)}, so nothing will fit it")
    in_group: dict[str, str] = {}
    for name, group in plan.fit_groups.items():
        not_estimated = [m for m in group.members if m not in plan.fits]
        if not_estimated:
            add("error", "fit-group", name, f"group {name}: {', '.join(not_estimated)} not estimated; a group fits estimated "
                                            "parameters as one (estimate each, or take it out of the group)")
        for member in group.members:
            if member in in_group:
                add("error", "fit-group", name, f"{member} is in two groups ({in_group[member]}, {name})")
            in_group[member] = name
            record = cpf.get(member)
            if record is None or not isinstance(record.value, int | float) or isinstance(record.value, bool) \
                    or record.value <= 0:
                add("error", "fit-group", name, f"group {name}: {member} needs a positive start value, which the factor "
                                                "scales")
        estimated = [plan.fits[m] for m in group.members if m in plan.fits]
        shared = set(FIT_STAGES).intersection(*(set(f.stages) for f in estimated)) if estimated else set()
        if estimated and not shared:
            add("error", "fit-group", name, f"group {name}: its members are not estimated at a common stage, so they are "
                                            "never fitted together")
        if not 0 < group.lower <= 1 <= group.upper or group.lower == group.upper:
            add("error", "fit-group", name, f"group {name}: its factor's bounds [{group.lower:g}, {group.upper:g}] must "
                                            "contain 1 (the members' start values) and be above 0")
    budget = plan.structure.campaign_budget_seconds
    defaults = default_fits(plan, cpf)
    for stage in FIT_STAGES:  # each stage's share of the budget (MS-01), and what a fit at that stage keeps in reserve
        share = budget * BUDGET_FRACTION[stage]
        fitted = (any(stage in fit.stages for fit in plan.fits.values()) or any(stage in d.stage for d in defaults.values())) \
            and stage in roles.values()
        if fitted and share <= FIT_RESERVE_S:
            add("warning", "budget", stage, f"{stage} gets {share / 60:.0f} min of the {budget / 3600:g} h budget (MS-01: "
                                            f"{BUDGET_FRACTION[stage]:.0%}), and a fit keeps {FIT_RESERVE_S // 60} min of it in "
                                            f"reserve: its fit cannot run, so the stage escalates. More than "
                                            f"{FIT_RESERVE_S / BUDGET_FRACTION[stage] / 3600:.1f} h leaves it time")
    for application in plan.structure.applications:
        lines = list(application.problems(cpf))
        subjects = application.inputs.get("n_subjects")
        if application.template == "vbe-crossover" and isinstance(subjects, int) and not isinstance(subjects, bool) \
                and subjects == 1:
            lines.append(f"{application.template}: Subjects per trial: at least 2 (a crossover's 90 % confidence interval "
                         "needs two subjects; the engine refuses fewer)")
        for n, line in enumerate(lines, 1):
            add("error", "application", f"{application.template}:{n}", line)
    for code in plan.structure.application_codes:
        status, reason = APPLICATION_SUPPORT.get(code, ("not_supported", "the campaign does not know this application"))
        if status in ("not_supported", "partial"):
            said = "not supported yet" if status == "not_supported" else "partly supported"
            add("warning", "application-unsupported", code, f"{application_label(code)}: {said} — {reason}")
    # every required slot has a how-filled state (slot-first plan, decision 3; T11): "empty and unnoticed" is not one
    for line in project_slot_gate(cpf, rows, plan.structure.application_codes).blocking:
        add("error", "slot", line.slot_id, line.text)
    # the Data room's send (plan 2026-11-24 §7, B7): its applications and its plan roles, where the plan differs;
    # acknowledged, each is a limitation of the MAP (MS-01's split itself is not changed)
    structure = plan.structure
    if structure.room_applications and set(structure.room_applications) != set(structure.application_codes):
        add("warning", "room-applications", "applications",
            f"The Data room's question is for {', '.join(structure.room_applications)}; the plan's applications are "
            f"{', '.join(structure.application_codes) or 'none'} (the brief's"
            + (" and the room's)" if structure.applications_from_room else ", set by a person on Start)"))
    for s in plan.studies:
        planned = structure.room_roles.get(s.study_id)
        role = plan.placements[s.study_id].role
        placed = ("calibration" if role in TRAINING else "verification" if role in ("S5", "S6")
                  else "selection" if role == "SELECTION" else "supportive use")
        if planned and planned != placed:
            add("warning", "room-roles", s.study_id,
                f"{s.study_id}: the Data room's plan uses it for {planned}; the plan places it in {role} ({placed}, "
                "MS-01 §3.3)")
    if plan.structure.model_risk is None:
        add("error", "risk", "model_risk", "Set the model risk (low, medium or high): it decides the acceptance criteria "
                                           "every round is judged by (ICH M15), and it is never assumed")
    elif (target := applied_internal_target(plan.structure)[0]) is not None:
        widest = loosest_internal_target(plan.structure.model_risk)
        if target > widest + 1e-9:
            add("error", "target", "internal_target_pe",
                f"The internal target |prediction error| ≤ {target:g} % is looser than the "
                f"{plan.structure.model_risk} tier, which allows at most {widest:.1f} %: MS-01 §8 allows a stricter "
                "target only")
    return out


def blocking(violations: list[Violation]) -> list[Violation]:
    return [v for v in violations if v.severity == "error" or not v.acknowledged]


# --- changes ---------------------------------------------------------------------------------------------------


def place(plan: ModelPlan, study_id: str, role: str, *, by: str, reason: str) -> ModelPlan:
    """A person places a study (drag and drop on D3): the placement is userLocked with the reason."""
    plan.study(study_id)
    if role not in ROLES:
        raise PlanError(f"{role!r} is not a role ({', '.join(ROLES)})")
    if not reason.strip():
        raise PlanError("a manual move needs a reason (one sentence at least)")
    placements = {**plan.placements, study_id: Placement(role=role, by=by, userLocked=True, reason=reason, at=_now())}  # type: ignore[arg-type]
    return with_s2_elimination(plan.model_copy(update={"placements": placements}))


def unlock(plan: ModelPlan, study_id: str) -> ModelPlan:
    """Give a study back to the default (its lock removed)."""
    view = plan.study(study_id)
    return with_s2_elimination(plan.model_copy(update={"placements": {**plan.placements, study_id: Placement(role=view.default_role)}}))


def set_fit(plan: ModelPlan, parameter: str, fit: dict[str, Any] | None, *, by: str, reason: str) -> ModelPlan:
    """A person estimates a parameter (it is no longer held fixed), or takes the fit back: the parameter is then fixed, or
    an MS-01 candidate the diagnosis may fit within MS-01's default (D-37)."""
    fits = dict(plan.fits)
    held = dict(plan.held_fixed)
    if fit is None:
        fits.pop(parameter, None)
    else:
        if not float(fit["lower"]) < float(fit["upper"]):
            raise PlanError(f"{parameter}: the lower bound {fit['lower']:g} must be below the upper bound {fit['upper']:g}")
        fits[parameter] = FitChoice(**fit, by=by, userLocked=True, reason=reason)
        held.pop(parameter, None)
    return plan.model_copy(update={"fits": fits, "held_fixed": held})


def _candidate(plan: ModelPlan, parameter: str) -> bool:
    return any(parameter in ids for ids in plan.fit_candidates.values())


def hold_fixed(plan: ModelPlan, parameter: str, *, by: str, reason: str) -> ModelPlan:
    """A person keeps an MS-01 fit candidate fixed (D-37): the diagnosis does not fit it, and a fit the person had set
    for it goes."""
    if not _candidate(plan, parameter):
        raise PlanError(f"{parameter} is not an MS-01 fit candidate: it stays fixed unless you estimate it")
    if not reason.strip():
        raise PlanError("keeping a candidate fixed needs a reason")
    fits = {k: v for k, v in plan.fits.items() if k != parameter}
    return plan.model_copy(update={"fits": fits, "held_fixed": {**plan.held_fixed, parameter: Hold(by=by, reason=reason)}})


def release(plan: ModelPlan, parameter: str) -> ModelPlan:
    """A held candidate back to MS-01's default: the diagnosis may fit it again (D-37)."""
    if parameter not in plan.held_fixed:
        raise PlanError(f"{parameter} is not held fixed")
    return plan.model_copy(update={"held_fixed": {k: v for k, v in plan.held_fixed.items() if k != parameter}})


def set_group(plan: ModelPlan, name: str, group: dict[str, Any] | None, *, by: str, reason: str) -> ModelPlan:
    """A person fits estimated parameters as one, through one factor (PI-4 B2), saying why (``reason``) and where their
    split comes from (``split_source``); or takes the group back (``group`` None), and the members are fitted each on
    its own again."""
    groups = dict(plan.fit_groups)
    if group is None:
        if name not in groups:
            raise PlanError(f"no group {name!r}")
        groups.pop(name)
        return plan.model_copy(update={"fit_groups": groups})
    if not reason.strip():
        raise PlanError("a group needs a reason: why its members are fitted as one")
    try:
        choice = FitGroupChoice(**group, by=by, reason=reason)
        # the CPF's own rules (name, members, the factor's bounds) say what a group may be
        FitGroup(name=name, members=choice.members, lower=choice.lower, upper=choice.upper, scale=Scale(choice.scale),
                 reason=reason, split_source=choice.split_source)
    except ValueError as exc:
        raise PlanError(f"group {name}: {exc}") from exc
    elsewhere = {m: other for other, g in groups.items() if other != name for m in g.members}
    if taken := [f"{m} (in {elsewhere[m]})" for m in choice.members if m in elsewhere]:
        raise PlanError(f"group {name}: already in another group: {', '.join(taken)}")
    if missing := [m for m in choice.members if m not in plan.fits]:
        raise PlanError(f"group {name}: estimate {', '.join(missing)} first; a group fits estimated parameters as one")
    groups[name] = choice
    return plan.model_copy(update={"fit_groups": groups})


def set_structure(plan: ModelPlan, key: str, value: Any, *, by: str, reason: str) -> ModelPlan:
    if key not in Structure.model_fields or key in ("locked", "reasons"):
        raise PlanError(f"{key!r} is not a structure choice")
    if not reason.strip():
        raise PlanError("a structure change needs a reason")
    current = plan.structure.model_dump()
    if key == "applications":  # each pinned at the registry's version of its template; an unknown one is refused
        try:
            value = tuple(MapApplication.pinned(a["template"], a.get("inputs")) for a in value)
        except (KeyError, TypeError) as exc:
            raise PlanError(f"applications: each names a known analysis template and its inputs ({exc})") from exc
    current[key] = value
    current["locked"] = tuple(dict.fromkeys([*plan.structure.locked, key]))
    current["reasons"] = {**plan.structure.reasons, key: f"{reason} ({by})"}
    return with_s2_elimination(plan.model_copy(update={"structure": Structure.model_validate(current)}))


def acknowledge(plan: ModelPlan, violation_id: str, *, by: str, reason: str) -> ModelPlan:
    if not reason.strip():
        raise PlanError("an acknowledgment needs a reason")
    return plan.model_copy(update={"acknowledged": {**plan.acknowledged, violation_id: f"{reason} ({by})"}})


def add_proposal(plan: ModelPlan, kind: str, target: str, value: dict[str, Any], *, reason: str, by: str) -> tuple[ModelPlan, str]:
    """An agent's departure. Refused (with why) when it touches a person's choice; otherwise PENDING in the diff."""
    if kind == "role":
        plan.study(target)
        if plan.placements[target].userLocked:
            return plan, f"REFUSED: {target} was placed by a person ({plan.placements[target].reason}); it is not overwritten"
        if value.get("role") not in ROLES:
            return plan, f"REFUSED: {value.get('role')!r} is not a role"
    elif kind == "fit":
        if target in plan.fits and plan.fits[target].userLocked:
            return plan, f"REFUSED: the fit of {target} was set by a person; it is not overwritten"
    proposal = Proposal(id=f"pr-{uuid.uuid4().hex[:8]}", kind=kind, target=target, value=value, reason=reason, by=by)  # type: ignore[arg-type]
    pending = [p for p in plan.proposals if not (p.status == "PENDING" and p.kind == kind and p.target == target)]
    return plan.model_copy(update={"proposals": (*pending, proposal)}), f"PROPOSED {proposal.id}"


def decide_proposal(plan: ModelPlan, proposal_id: str, *, accept: bool, by: str, reason: str) -> ModelPlan:
    proposal = next((p for p in plan.proposals if p.id == proposal_id), None)
    if proposal is None or proposal.status != "PENDING":
        raise PlanError(f"no pending proposal {proposal_id}")
    if not reason.strip():
        raise PlanError("a decision needs a reason")
    if accept:
        why = f"accepted {proposal.by}'s proposal: {proposal.reason} — {reason}"
        if proposal.kind == "role":
            plan = place(plan, proposal.target, proposal.value["role"], by=by, reason=why)
        else:
            plan = set_fit(plan, proposal.target, proposal.value, by=by, reason=why)
    decided = proposal.model_copy(update={"status": "ACCEPTED" if accept else "REJECTED", "decided_by": by,
                                          "decision_reason": reason})
    return plan.model_copy(update={"proposals": tuple(decided if p.id == proposal_id else p for p in plan.proposals)})


def diff(plan: ModelPlan) -> list[dict[str, Any]]:
    """Everything that departs from the MS-01 default: placements, fits, structure, and the agent's pending proposals."""
    out = []
    for s in plan.studies:
        p = plan.placements[s.study_id]
        if p.role != s.default_role:
            out.append({"kind": "role", "target": s.study_id, "from": s.default_role, "to": p.role, "by": p.by,
                        "reason": p.reason, "status": "APPLIED"})
    for pid, fit in plan.fits.items():
        out.append({"kind": "fit", "target": pid, "from": "fixed", "to": f"fitted in {', '.join(fit.stages)} "
                    f"[{fit.lower:g}, {fit.upper:g}] {fit.scale}", "by": fit.by, "reason": fit.reason, "status": "APPLIED"})
    for pid, hold in plan.held_fixed.items():
        out.append({"kind": "fit", "target": pid, "from": "MS-01 default", "to": "held fixed", "by": hold.by,
                    "reason": hold.reason, "status": "APPLIED"})
    for name, group in plan.fit_groups.items():
        out.append({"kind": "group", "target": name, "from": "each fitted on its own",
                    "to": f"{', '.join(group.members)} fitted as one, factor [{group.lower:g}, {group.upper:g}] {group.scale}; "
                          f"split from {group.split_source}", "by": group.by, "reason": group.reason, "status": "APPLIED"})
    for key in plan.structure.locked:
        to = getattr(plan.structure, key)
        if key == "applications":
            to = [f"{a.template} {a.template_version}" for a in to]
        elif isinstance(to, int | float) and not isinstance(to, bool):   # the budget, the internal target: as text
            to = f"{to:g}"
        out.append({"kind": "structure", "target": key, "from": "brief / default", "to": to,
                    "by": "person", "reason": plan.structure.reasons.get(key, ""), "status": "APPLIED"})
    for pr in plan.proposals:
        if pr.status == "PENDING":
            to = pr.value.get("role") if pr.kind == "role" else f"fitted in {', '.join(pr.value.get('stages', []))}"
            current = plan.placements[pr.target].role if pr.kind == "role" else ("fitted" if pr.target in plan.fits else "fixed")
            out.append({"kind": pr.kind, "target": pr.target, "from": current, "to": to, "by": pr.by, "reason": pr.reason,
                        "status": "PENDING", "proposal": pr.id})
    return out


# --- MAP from plan ---------------------------------------------------------------------------------------------


def gfr_ceiling(plan: ModelPlan, cpf: CPF) -> Ceiling | None:
    """The GFR fraction's ceiling for this plan (MS-01 v1.4 §2.2, T37): from the individuals PK-Sim read for its studies
    and the compound's fu; None until they are read (then a person sets the bound)."""
    return plan_ceiling(plan.kidney, tuple(s.study_id for s in plan.studies), cpf, fu_upper=_fu_upper(plan, cpf))


def workspace_gfr_ceiling(ws: Workspace) -> float | None:
    """The GFR fraction's ceiling for the evidence check and the slot cross-check (T44): 1 / (FF × fu) from the
    individuals PK-Sim read for the current plan and the compound's own fu (its CPF value), not the highest fu a fit may
    reach, which only the fit's own bound takes (`gfr_ceiling`; owner, 2026-12-09; T45). None without a plan, a CPF, a
    reading or an fu: then the registry's [0, 10] applies."""
    from modeler_project.inputs import current_cpf

    _, plan = current(ws)
    cpf = current_cpf(ws) if plan is not None else None
    if plan is None or cpf is None:
        return None
    ceiling = plan_ceiling(plan.kidney, tuple(s.study_id for s in plan.studies), cpf)
    return ceiling.upper if ceiling else None


def target_gfr_ceiling(ws: Workspace, target: str) -> float | None:
    """The plan's GFR-fraction ceiling when `target` is the GFR fraction (else None): what a proposal and the landing
    preview pass to `evidence.assess`, so both check the same bound (T44)."""
    from pbpk_domain import parameters

    return workspace_gfr_ceiling(ws) if parameters.canonical(target) == parameters.CEILING_KEY else None


def _fu_upper(plan: ModelPlan, cpf: CPF) -> float | None:
    """The highest fu a fit may reach in this plan: a person's fit's upper bound, the CPF's own fit policy, or MS-01's
    default for a candidate the diagnosis may fit (a predicted fu, D-37); None while fu stays fixed."""
    if (fit := plan.fits.get("bind.fu")) is not None:
        return fit.upper
    record = cpf.get("bind.fu")
    if record is None or "bind.fu" in plan.held_fixed:
        return None
    if record.fit_policy is not None:
        return record.fit_policy.upper
    if not any("bind.fu" in ids for ids in plan.fit_candidates.values()):
        return None
    default = ms01_default(record)
    return default.upper if default is not None else None


def with_kidney(plan: ModelPlan, read: KidneyRead) -> ModelPlan:
    """The plan with the individuals' kidneys PK-Sim read for it (T37)."""
    return plan.model_copy(update={"kidney": read})


def kidney_lines(plan: ModelPlan, cpf: CPF) -> tuple[str, ...]:
    """What the MAP records of the GFR fraction's ceiling (T37): each simulated individual's kidney as PK-Sim built it,
    the ceiling and the fu it takes, or why there is none."""
    read = plan.kidney
    if cpf.get("elim.renal.gfr_fraction") is None and read is None:
        return ()
    ceiling = gfr_ceiling(plan, cpf)
    if read is None:
        return (("GFR fraction (MS-01 v1.4 §2.2, UNVERIFIED): no ceiling, the simulated individuals were not read from "
                 "PK-Sim; its bounds are a person's"),)
    kidneys = "; ".join(f"{sid}: GFR {k.gfr_l_min * 1000:.4g} ml/min, kidney blood flow {k.blood_flow_l_min * 1000:.4g} "
                        f"ml/min, hematocrit {k.hematocrit:g}, FF {k.filtration_fraction:.3g}"
                        for sid, k in sorted(read.individuals.items()))
    head = (f"GFR fraction ceiling 1 / (FF × fu) = {ceiling.upper:g} (MS-01 v1.4 §2.2, UNVERIFIED until the SME signs; "
            f"{ceiling.basis})" if ceiling else
            "GFR fraction (MS-01 v1.4 §2.2, UNVERIFIED): no ceiling" + (f" ({'; '.join(read.problems)})" if read.problems else
                                                                      " (no fu, a reading not from PK-Sim, or the studies "
                                                                      "changed since the reading)"))
    return (f"{head}. Simulated individuals read from {read.engine_kind} {read.engine}".rstrip() + f" ({read.read_at}): {kidneys}",)


def default_fits(plan: ModelPlan, cpf: CPF) -> dict[str, FitPolicy]:
    """D-37: every MS-01 fit candidate a person neither estimates nor holds fixed, with MS-01 §2.2's default bounds and
    scale (`estimation.ms01_default`) as its fit policy at the stages it is a candidate at, so the diagnosis may fit it
    there; it never has to. A candidate MS-01 gives no default for, keeps fixed (a measured fu), or whose start value
    lies outside its default stays fixed unless a person frees it, and so does one the CPF already bounds."""
    stages: dict[str, list[str]] = {}
    for stage, ids in plan.fit_candidates.items():
        for pid in ids:
            stages.setdefault(pid, []).append(stage)
    out = {}
    ceiling = gfr_ceiling(plan, cpf)
    for pid, at in stages.items():
        record = cpf.get(pid)
        if pid in plan.fits or pid in plan.held_fixed or record is None or record.fit_policy or record.plausibility:
            continue
        default = ms01_default(record, ceiling_for(pid, ceiling))
        if default is not None:
            out[pid] = FitPolicy(stage=tuple(at), lower=default.lower, upper=default.upper, scale=Scale(default.scale))
    return out


def default_fit_limitation(plan: ModelPlan, cpf: CPF) -> tuple[str, ...]:
    """What the MAP says of the candidates the diagnosis may fit within MS-01's defaults (D-37), and that those bounds
    are provisional."""
    defaults = default_fits(plan, cpf)
    if not defaults:
        return ()
    current = bounds_rule()
    listed = "; ".join(f"{pid} in {', '.join(p.stage)} [{p.lower:g}, {p.upper:g}] {p.scale.value}" for pid, p in defaults.items())
    line = (f"The diagnosis may fit {len(defaults)} MS-01 candidate(s) within MS-01 §2.2's default bounds ({current.source}, "
            f"data rule v{current.version}, {current.status} until the SME signs; D-37): {listed}")
    return (line,)


def campaign_cpf(plan: ModelPlan, cpf: CPF) -> CPF:
    """CPF v1 with the plan's fit choices, and MS-01's default for every other fit candidate (D-37), as fit policies
    (status and values unchanged)."""
    defaults = default_fits(plan, cpf)
    records = []
    for record in cpf.parameters:
        fit = plan.fits.get(record.id)
        if fit is not None:
            record = record.model_copy(update={"fit_policy": FitPolicy(stage=fit.stages, lower=fit.lower, upper=fit.upper,
                                                                       scale=Scale(fit.scale))})
        elif record.id in defaults:
            record = record.model_copy(update={"fit_policy": defaults[record.id]})
        records.append(record)
    # the person's fit groups (PI-4 B2), signed with the MAP; one whose members the CPF does not hold is left out (the
    # validator says why, and the MAP cannot be signed until it is fixed)
    ids = {r.id for r in records}
    planned = tuple(FitGroup(name=name, members=g.members, lower=g.lower, upper=g.upper, scale=Scale(g.scale),
                             reason=g.reason, split_source=g.split_source)
                    for name, g in plan.fit_groups.items() if set(g.members) <= ids)
    taken = {m for g in planned for m in g.members}
    groups = (*(g for g in cpf.fit_groups if g.name not in plan.fit_groups and not taken & set(g.members)), *planned)
    return CPF(compound=cpf.compound, version=cpf.version, parameters=tuple(records), note=cpf.note, fit_groups=groups)


def plan_split(plan: ModelPlan) -> SplitResult:
    """The plan's assignments as the MAP's split; its departures and acknowledged warnings recorded with their reasons."""
    base = _split_of(plan)
    changes = [f"Plan change: {d['target']} {d['from']} → {d['to']} by {d['by']}: {d['reason']}"
               for d in diff(plan) if d["status"] == "APPLIED"]
    return base.model_copy(update={"rationale": (*plan.default_rationale, *changes)})


def map_from_plan(plan: ModelPlan, cpf: CPF, rows: list[dict[str, Any]], *, exploratory: bool = False,
                  acknowledged_limitations: bool = True, grades: Mapping[str, str] | None = None) -> MapDocument:
    """The MAP, deterministically, from the plan. Refused while the validator has a blocking violation. ``grades`` maps
    a CPF id to its kept source's evidence grade, as the review shows it (`review.grades`); the MAP records them."""
    violations = validate(plan, cpf, rows, exploratory=exploratory)
    if blocking(violations):
        raise PlanError("the plan has open rule violations: " + "; ".join(v.message for v in blocking(violations)))
    split = plan_split(plan)
    limits = (*map_limitations(plan, violations if acknowledged_limitations else []), *default_fit_limitation(plan, cpf),
              *kidney_lines(plan, cpf), *slot_limitations(plan, cpf, rows))
    split = split.model_copy(update={"limitations": limits})
    doc, _ = default_map(campaign_cpf(plan, cpf), rows, plan.structure, split=split,
                         internal_target_pe=applied_internal_target(plan.structure)[0], grades=grades)
    return doc


# --- persistence ---------------------------------------------------------------------------------------------


def current(ws: Workspace) -> tuple[ArtifactVersion | None, ModelPlan | None]:
    version = ws.latest(ArtifactKind.MODEL_PLAN, MAIN)
    return version, (ModelPlan.from_content(version.content) if version else None)


def save(ws: Workspace, plan: ModelPlan, *, by: str, reason: str, derived_from=()) -> ArtifactVersion:
    version, _ = current(ws)
    upstream = tuple(derived_from) or (version.derived_from if version else ())
    return ws.commit(ArtifactKind.MODEL_PLAN, MAIN, plan.to_content(), derived_from=upstream, actor=by, reason=reason)
