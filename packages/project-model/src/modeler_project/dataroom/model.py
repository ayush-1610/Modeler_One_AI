"""What the Data room holds and shows (plan 2026-11-21 v2 §5-§8): every value with its source and status.

Frozen pydantic, like the rest of the domain. Nothing here computes; `extract`, `clinical`, `invitro` and `assemble`
fill these from the agents' descriptions and the delivery's cells.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_intake.room_specs import Fact, FileTriage, QuestionCard, TableDescription

Status = Literal["verified", "sponsor", "literature", "calculated", "entered", "conflict", "missing"]
Severity = Literal["error", "warning", "info"]
Role = Literal["development", "calibration", "verification", "prediction"]


class _B(BaseModel):
    # every field is in every answer (the API serves these as they are), so the contract marks each one required
    model_config = ConfigDict(frozen=True, extra="forbid", json_schema_serialization_defaults_required=True)


class Chip(_B):
    """Where a value was read: a file, a part (p3, sheet:Name, body), a line and a cell of it."""

    file: str
    sha256: str = ""
    part: str
    line: int
    cell: int | None = None          # 1-based cell of the line; None: the whole line (a quote)
    text: str = ""                   # the cell's or the quote's text as written
    box: tuple[float, float, float, float] | None = None   # a page cell: points, top-left origin
    ref: str = ""                    # a sheet cell's A1 address; a Word table cell


class Problem(_B):
    code: str                        # e.g. QUOTE_NOT_FOUND, ROW_SHORT, MEAN_ROW_DIFFERS
    message: str                     # one plain sentence
    severity: Severity = "warning"
    where: Chip | None = None


class Value(_B):
    """One input or finding, as the report shows it: value, unit, source(s), status."""

    key: str                         # e.g. substance.mw, study.17-06-138.n_completed
    label: str
    value: float | str | None = None
    unit: str = ""
    as_written: str = ""
    status: Status = "sponsor"
    sources: tuple[Chip, ...] = ()
    rule: str = ""                   # a calculated value: how
    note: str = ""
    others: tuple[Value, ...] = ()   # a conflict: the other sources' values


# --- read from the delivery --------------------------------------------------------------------------------------------


class ReadCell(_B):
    role: str
    text: str
    chip: Chip
    label: str = ""
    unit: str = ""
    time: float | None = None
    group: str = ""


class ReadRow(_B):
    line: int
    cells: tuple[ReadCell, ...]
    summary: str = ""                # "mean", "rsd" …: the client's own summary line


class ReadTable(_B):
    id: str                          # stable: file sha · part · first line
    description: TableDescription
    sha256: str = ""
    rows: tuple[ReadRow, ...] = ()
    problems: tuple[Problem, ...] = ()
    decimal_comma: bool = False      # its numbers use a decimal comma ("0,058"): `extract.uses_decimal_comma`


class CheckedFact(_B):
    fact: Fact
    ok: bool
    chip: Chip | None = None
    number: float | None = None      # the value as a number, when it is one
    problem: str = ""


# --- clinical ----------------------------------------------------------------------------------------------------------


class Sample(_B):
    subject: str                     # one id however written (`clinical.subject_id`: "007" is 7)
    period: str = ""
    treatment: str = ""
    sequence: str = ""
    time_h: float
    text: str
    value: float | None              # None: missing or below the LLOQ (see blq)
    actual_h: float | None = None    # the actual sampling time, when the line gives one (kept for Tmax beside the client's)
    blq: bool = False
    missing: bool = False
    chip: Chip | None = None
    subject_text: str = ""           # the subject as the file writes it ("007"), for a value-by-value key
    analyte: str = ""                # what was measured, as written: the line's analyte cell, else the table's constant


class Arm(_B):
    treatment: str                   # the code as the data writes it (A, B, R, T …)
    meaning: str = ""                # as the client defines it ("reference product")
    product: str = ""                # the question card's product
    role: str = ""                   # reference / test / original / reformulated
    source: Chip | None = None
    tied: str = ""                   # how code tied it to its product when no document names it (said on the page)


class MeanPoint(_B):
    time_h: float
    n: int                           # values in the arithmetic mean (below the LLOQ counted as 0)
    mean: float | None
    sd: float | None
    n_geo: int                       # quantifiable values in the geometric mean
    geomean: float | None
    n_blq: int = 0
    n_missing: int = 0


class ArmProfile(_B):
    treatment: str
    analysis_set: str
    n_subjects: int
    points: tuple[MeanPoint, ...]


class SubjectNca(_B):
    subject: str
    period: str
    treatment: str
    cmax: float | None = None
    tmax: float | None = None
    tmax_actual: float | None = None  # the actual time of our Cmax sample, when the data gives actual times
    auc_t: float | None = None        # linear-up/log-down (ours)
    auc_t_linear: float | None = None  # linear trapezoidal (as most CROs compute it)
    auc_inf: float | None = None
    t_half: float | None = None
    lambda_z: float | None = None
    client: dict[str, float] = Field(default_factory=dict)       # the client's values for this profile, by role
    # percent (tmax: hours), ours − the client's, under the NCA settings that reproduce the client (`NcaReproduction`)
    differences: dict[str, float] = Field(default_factory=dict)
    # each compared value's tier (dataroom_rules nca.reproduce, UNVERIFIED): pass (our own settings reproduce it),
    # explained (the settings found do), investigate (a setting differs), differ (no setting tried explains it: ask)
    tiers: dict[str, str] = Field(default_factory=dict)
    settings_note: str = ""           # a setting of this profile alone (its own λz window), when one reproduces it
    # ours under the study's NCA settings that reproduce the client's (`NcaReproduction.settings`; actual times when the
    # client used them): cmax, auc_t, auc_inf, what the study's BE is computed from (T36); empty when none was found
    as_client: dict[str, float] = Field(default_factory=dict)


class NcaSettings(_B):
    """One combination of the NCA settings a client may have used (dataroom_rules nca.reproduce), in words."""

    integration: str                 # linear-up/log-down, linear trapezoidal
    time_basis: str                  # nominal, actual
    blq: str                         # the below-the-LLOQ rule
    lambda_z: str                    # the best adjusted R², the last n points


class NcaReproduction(_B):
    """The client's NCA reproduced, its method found (plan 2026-11-24 §8 feature 3): the settings that reproduce most of
    the client's values, which of them those values tell apart, and how many values fall in each tier."""

    settings: NcaSettings
    told_apart: tuple[str, ...] = ()       # integration, time_basis, blq, lambda_z: the client's values decide these
    not_told: dict[str, str] = Field(default_factory=dict)   # a setting they do not decide -> why
    compared: int = 0                      # the client's values compared (Cmax, Tmax, AUCs, t½, λz)
    passed: int = 0                        # reproduced with our own settings
    explained: int = 0                     # reproduced only with the settings found
    investigate: int = 0                   # within the investigate tier: a setting differs
    differ: int = 0                        # beyond it under every setting tried: the data differ, ask
    tiers: str = ""                        # the tiers in words, with the rules' version
    summary: str = ""


class ClientMeanPoint(_B):
    time_h: float
    value: float | None = None
    spread: float | None = None            # as the table states it (SD, CV %, SEM, geometric SD …)
    n: int | None = None
    sd: float | None = None                # the SD: as stated, or SEM × √n where the table states n


class ClientMean(_B):
    """A mean profile as the client's own table states it (plan 2026-11-24 §8 feature 5): which statistic and which
    spread, read from the table's own words, never assumed; SEM is turned into SD only where n is stated."""

    group: str = ""                         # the treatment, period or day as written
    statistic: Literal["arithmetic_mean", "geometric_mean", "median", ""] = ""
    statistic_as_written: str = ""
    spread: Literal["sd", "cv_percent", "sem", "geometric_sd", "geometric_cv_percent", "range", ""] = ""
    spread_as_written: str = ""
    n: int | None = None                    # one n for every time, when the table states it so
    points: tuple[ClientMeanPoint, ...] = ()
    unit: str = ""
    note: str = ""
    sources: tuple[Chip, ...] = ()


class SubjectSet(_B):
    name: str                        # dosed, completed, evaluable, modeling, auc, client_statistical
    label: str
    subjects: tuple[str, ...]
    rule: str
    source: Status = "calculated"
    sources: tuple[Chip, ...] = ()


class Exposure(_B):
    treatment: str
    analysis_set: str
    n: int
    metric: str                      # cmax, auc_t, auc_inf, tmax
    statistic: str                   # geometric_mean, arithmetic_mean, median
    value: float | None
    unit: str = ""
    client: float | None = None
    difference_percent: float | None = None


class BeResult(_B):
    """One metric's average bioequivalence of a study, computed by code from its subjects' values (plan 2026-11-26 §7
    phase 3; the corpus audit's R01, R50, R55; decision D3: the CVw shown to confirm), beside the CSR's."""

    metric: str                      # cmax, auc_t, auc_inf
    label: str                       # Cmax, AUC0–t, AUC0–inf
    test: str                        # the treatments as the data write them
    reference: str
    source: Literal["ours", "client"]  # our NCA, or the client's NCA values of the same subjects
    analysis_set: str
    design: str                      # 2x2 crossover, paired (sequences not known), parallel
    n: int
    n_by_group: tuple[int, ...] = ()
    df: int
    gmr_percent: float
    ci_low_percent: float
    ci_high_percent: float
    cv_percent: float | None = None  # within-subject (CVw) for a crossover, between-subject for a parallel study
    within_limits: bool
    conclusion: str                  # written from the numbers (R50)
    zone_low_percent: float | None = None   # R55: the GMRs this CVw and n conclude bioequivalent (crossover only)
    zone_high_percent: float | None = None
    csr: dict[str, float] = Field(default_factory=dict)              # the CSR's ratio, ci_low, ci_high, cv (percent)
    csr_difference_pp: dict[str, float] = Field(default_factory=dict)
    csr_status: Literal["reproduced", "differs", "none"] = "none"
    rule: str = ""                   # the method, written out


class DoseCard(_B):
    """The dose in both bases (the corpus audit's R14): as written, its basis, the two molecular weights, the dose as
    the free base (what PK-Sim is given) and as the salt, and the molar dose."""

    dose_written: str
    basis: Literal["salt", "base", "unknown"]
    salt: str = ""                   # the salt form, as written
    mw_base: float | None = None
    mw_salt: float | None = None
    dose_as_base_mg: float | None = None
    dose_as_salt_mg: float | None = None
    molar_dose_umol: float | None = None
    rule: str = ""
    sources: tuple[Chip, ...] = ()
    # T25: the other basis's amount as the line itself states it ("500 mg <salt> (equivalent to 390 mg <base>)")
    stated_base_mg: float | None = None
    stated_salt_mg: float | None = None
    # who set the basis: "" when code read it from the files, else the person who chose it (decision `dose-basis`)
    basis_by: str = ""
    basis_reason: str = ""
    basis_read: Literal["salt", "base", "unknown"] = "unknown"   # the basis code read from the files, before any choice


class RoomStudy(_B):
    """One clinical study as the room shows it (named apart from the API's other study views)."""

    study_id: str
    # the analyte these profiles are of, as the data writes it ("" when the data names none). A study that measured
    # several is viewed once per analyte: `DataRoomView.studies` holds the one the model is compared with (decision
    # analyte:<study>), `DataRoomView.other_analytes` the others (metabolites, a labelled tracer)
    analyte: str = ""
    facts: tuple[Value, ...] = ()
    arms: tuple[Arm, ...] = ()
    periods: tuple[str, ...] = ()
    times_h: tuple[float, ...] = ()
    sets: tuple[SubjectSet, ...] = ()
    excluded: dict[str, str] = Field(default_factory=dict)       # subject -> why (out of the modeling set)
    profiles: tuple[ArmProfile, ...] = ()
    nca: tuple[SubjectNca, ...] = ()
    exposures: tuple[Exposure, ...] = ()
    # the study's bioequivalence computed by code on the chosen analysis set, from our NCA and the client's
    be: tuple[BeResult, ...] = ()
    nca_method_client: str = ""      # the trapezoid rule the client's values follow, as found
    nca_reproduction: NcaReproduction | None = None
    client_means: tuple[ClientMean, ...] = ()
    concentration_unit: str = ""
    lloq: float | None = None
    problems: tuple[Problem, ...] = ()
    # the concentration tables the profiles are read from, one chip per table (its file, part and first data line): the
    # source "Send to the model" gives each arm's dataset (ICH M15), and the place a Delivery confirmation is matched by
    sources: tuple[Chip, ...] = ()


# --- in vitro ---------------------------------------------------------------------------------------------------------


class DissolutionView(_B):
    id: str
    product: str = ""
    batch: str = ""
    medium: str = ""
    ph: float | None = None
    ph_convention: float | None = None   # the medium is named without a pH: its pH by convention (D4), not yet used
    ph_by_convention: bool = False       # `ph` is that conventional pH, confirmed for the project (not stated)
    apparatus: str = ""
    rpm: float | None = None
    volume_ml: float | None = None
    n_units: int = 0
    times_min: tuple[float, ...] = ()
    mean: tuple[float, ...] = ()
    sd: tuple[float | None, ...] = ()
    client_mean: tuple[float | None, ...] = ()
    weibull: dict[str, float | str | bool | None] = Field(default_factory=dict)
    weibull_curve: tuple[tuple[float, float], ...] = ()   # the fitted curve: (min, % dissolved), drawn beside the means
    very_rapid: bool = False         # ≥ 85 % within 15 min
    plateau: bool = False
    sink_index: float | None = None  # Cs × V / dose: the medium's capacity for the dose (plan 2026-11-24 §8 feature 8)
    sink_basis: str = ""             # the solubility, volume and dose it is from
    sources: tuple[Chip, ...] = ()
    problems: tuple[Problem, ...] = ()


class F2View(_B):
    test: str                        # DissolutionView ids
    reference: str
    value: float | None
    similar: bool | None
    applicable: bool
    reasons: tuple[str, ...] = ()


class CompositionRow(_B):
    component: str
    function: str = ""
    amounts: dict[str, str] = Field(default_factory=dict)   # product -> amount as written (mg/unit or %)
    changed: bool = False
    # its functional class (dataroom_rules excipient_classes, UNVERIFIED; plan 2026-11-24 §8 feature 9): the class id
    # ("other" when none), its label, and whether its name or the function written beside it named it
    excipient_class: str = ""
    class_label: str = ""
    class_by: str = ""
    mg: dict[str, float] = Field(default_factory=dict)       # product -> mg per unit, where the files state mg
    sources: tuple[Chip, ...] = ()


class SolubilityRow(_B):
    medium: str
    ph: float | None = None
    ph_convention: float | None = None   # as on a dissolution profile (D4)
    ph_by_convention: bool = False
    solubility_mg_ml: float | None = None
    # a lower bound as written ("> 300 mg/mL"), in mg/mL: never the value unless a person chooses to use it, labelled
    # (decision solubility-bound, T26)
    lower_bound_mg_ml: float | None = None
    as_written: str = ""
    volume_for_dose_ml: float | None = None
    fraction_in_glass: float | None = None
    fraction_in_medium: float | None = None
    dose_number: float | None = None     # Do = dose / (250 mL × Cs) (Amidon 1995), for the room's dose
    sources: tuple[Chip, ...] = ()


class DoseNumber(_B):
    medium: str
    ph: float | None = None
    solubility_mg_ml: float
    dose_number: float


class LimitingStep(_B):
    """Which step may limit absorption (plan 2026-11-24 §8 feature 8): a product's dose against each measured solubility
    (the dose number, Amidon 1995) and what it says in words. `product` empty: the drug's one dose."""

    product: str = ""
    dose_mg: float
    dose_as_written: str = ""
    volume_ml: float
    dose_numbers: tuple[DoseNumber, ...] = ()
    statements: tuple[str, ...] = ()
    sources: tuple[Chip, ...] = ()


# --- what the modeler settles ---------------------------------------------------------------------------------------------


class Option(_B):
    id: str
    label: str
    detail: str = ""


# the room decision a subject a person left out of a study's analysis is recorded as (T68): exclusion:<study>:<subject>,
# chosen "out" (with the period and where it is written) or "in" (put back); and the one that says a study's report leaves
# no subject out of its analysis, when neither its statistical set nor its excluded subjects were read
EXCLUDED_BY_HAND = "exclusion"
NO_ONE_EXCLUDED = "report-exclusions"
# T84: the one that says a study's sets stand when the client states its statistical set as a count none of them has
SETS_STAND = "statistical-set"


class RoomDecision(_B):
    """A modeling choice waiting for the modeler (named apart from the API's other decisions)."""

    id: str                          # stable: e.g. analysis-set:17-06-138
    title: str
    question: str
    options: tuple[Option, ...]
    suggested: str                   # an option id
    why: str = ""
    evidence: tuple[Chip, ...] = ()
    chosen: str | None = None
    reason: str = ""
    by: str = ""
    at: str = ""
    # chosen on Inputs, not here (the owner's D1; plan 2026-11-26 §9, slice 5b): the room's suggestion and its evidence
    # go to Inputs as a proposal with the study's datasets; the room does not wait for it
    on_inputs: bool = False


class DataRequest(_B):
    id: str                          # A-01 … D-12
    area: Literal["A", "B", "C", "D"]
    title: str
    why: str
    wording: str = ""
    status: Literal["open", "not_needed", "answered"] = "open"
    checklist: str = ""
    input: str = ""                  # the PK-Sim input it would fill (an InputRow name), when a person may enter it


class PlanRow(_B):
    formulation: str
    condition: str
    observed: str
    role: Role
    why: str = ""


class InputChoice(_B):
    """One side of a conflict on a PK-Sim input: a value one source states, which a person may pick (T27)."""

    value: float | str
    unit: str = ""
    sources: tuple[Chip, ...] = ()


class InputRow(_B):
    """One PK-Sim input: the building block, the PK-Sim (or CPF) name, the value, its source and status."""

    block: Literal["compound", "formulation", "individual", "protocol", "event", "observed", "target"]
    owner: str = ""                  # the formulation, study or arm it belongs to
    name: str                        # PK-Sim name (harvested) or CPF id
    label: str
    value: float | str | None = None
    unit: str = ""
    status: Status = "missing"
    sources: tuple[Chip, ...] = ()
    decision: str = ""               # the decision it follows, when it depends on one
    note: str = ""
    origin: str = ""                 # "fitted": the files state the value was fitted to clinical PK (never "measured")
    choices: tuple[InputChoice, ...] = ()   # a conflict: the values the sources state, side by side, for a person to pick


class FileView(_B):
    path: str
    name: str
    sha256: str
    kind: str
    pages: int = 0
    ocr_pages: tuple[int, ...] = ()
    turned_pages: tuple[int, ...] = ()
    state: str = "read"
    reason: str = ""
    duplicate_of: str | None = None
    same_content_as: str | None = None
    triage: FileTriage | None = None
    # the checks of the file alone, made once when it is read (personal data): the room loads only the documents an
    # extraction points into, so a check on a file nobody extracts is made here (plan 2026-11-26 §9, slice 5d)
    checks: tuple[Problem, ...] = Field(default=(), exclude_if=lambda v: not v)
    # D-15 (T47): the file holds the values of a study blinded until the MAP is signed (`blinded_sources`, the rule Inputs
    # follows): listed, never served (its pages, parts and original); `blinded_by` names the studies, so the row says why
    blinded: bool = False
    blinded_by: tuple[str, ...] = ()


class Withheld(_B):
    """D-15 (T47): a study whose values the room leaves out until the MAP is signed, why, and the files withheld for it."""

    study: str
    why: str
    files: tuple[str, ...] = ()      # the paths of the room's files withheld whole for it


# --- what the question needs (plan 2026-11-24 §6: the requirement drafts per context of use, UNVERIFIED) ---------------

Coverage = Literal["found", "found_in_part", "missing", "to_ask", "absent", "person_checks", "not_from_delivery",
                   "not_needed", "context"]


class ReadPhrase(_B):
    """An application read from the question card, with the words that matched, as written ("'food effect' (question)")."""

    application: str                 # the application's id: a draft file, with its sub-context after a dot
    label: str
    words: tuple[str, ...] = ()


class PropertyRead(_B):
    """A compound, product or question property a trigger names (core.yaml's vocabulary), as code read it from the room."""

    name: str
    label: str
    how: str                         # code, brief or ask (core.yaml)
    value: str                       # in words; "not known" when code could not determine it
    known: bool = False
    basis: str = ""                  # what it was read from, or why it is not known
    sources: tuple[Chip, ...] = ()


class RequirementItem(_B):
    """One item of the checklist for this question, with its coverage (the ledger of plan §6.4): found where, missing
    with the files searched, not needed and why, or kept as context."""

    id: str                          # the draft item's id
    label: str
    group: str
    kind: str
    status: Literal["REQUIRED", "USUALLY_NEEDED", "CONDITIONAL", "OPTIONAL", "NOT_NEEDED"]   # as the draft gives it
    # where it stands for this question: the draft's status, a CONDITIONAL item by its trigger (applies: conditional;
    # not known: to_ask; not met: not_needed), or context (context_only.yaml)
    level: Literal["required", "usually_needed", "conditional", "to_ask", "optional", "not_needed", "context"]
    applies: Literal["yes", "no", "unknown", ""] = ""
    trigger: str = ""                # a CONDITIONAL item's condition, in words
    trigger_state: str = ""          # each condition as code found it
    escalates: str = ""              # a USUALLY_NEEDED item: when it becomes required
    why: str
    alternatives: tuple[str, ...] = ()
    record_with: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()    # the literature the draft cites
    by: tuple[str, ...] = ()         # the applications that set its status here
    others: tuple[str, ...] = ()     # another application's status for the same input, when lower
    coverage: Coverage
    coverage_text: str
    found: tuple[str, ...] = ()      # what in the room satisfies it, in words
    chips: tuple[Chip, ...] = ()
    searched: tuple[str, ...] = ()   # missing: the files searched
    room_gap: bool = False           # the room's vocabulary has no place (or only part of one) for it
    request: str = ""                # the data request that asks for it
    note: str = ""                   # the draft's note (UNVERIFIED: …)


class Requirements(_B):
    """The checklist for this question from the requirement drafts per context of use: a draft, UNVERIFIED, awaiting the
    owner's and the SME's review. No data plan, gate or live template reads it."""

    label: str                       # "draft, UNVERIFIED (awaiting the owner's and the SME's review)"
    version: str
    applications: tuple[str, ...]    # the applications in force (labels); none: the core items only
    chosen: bool                     # a person chose them; False: as read from the question card
    read: tuple[ReadPhrase, ...] = ()
    properties: tuple[PropertyRead, ...] = ()
    items: tuple[RequirementItem, ...] = ()
    no_checklist: tuple[str, ...] = ()  # Start's application codes (labels) that no room checklist covers


class Section(_B):
    id: str
    title: str
    finding: str = ""
    status: Literal["ok", "attention", "missing", "empty"] = "empty"
    computed: str = ""      # code's own finding; the writer's line replaces it only while it was written against this one


class MadeBy(_B):
    """Who wrote one stage's answer for one file (or, `file` empty, for the delivery): the evidence report's "How this
    report was made" (the governance review, 2026-11-22). `service`: where the model ran ("our server", or the cloud
    service the file was sent to); `switches`: each model that could not answer before it, and why."""

    stage: str
    file: str = ""
    model: str
    service: str
    prompt: str = ""
    at: str = ""
    note: str = ""
    switches: tuple[str, ...] = ()


class LayoutSection(_B):
    """One section of the page in its groups (plan 2026-11-26 §9, slice 5a): what it shows, as code placed it."""

    id: str                          # the map's section id (products, substance, release, design …)
    ref: str                         # group/section
    title: str
    holds: str = ""                  # what it will hold (the layers map's words; shown while it is empty, slice 5c)
    parts: tuple[str, ...]           # what it draws: question, products, substance, dissolution, studies, be …
    values: tuple[str, ...] = ()     # the keys of the values placed here
    dissolution: tuple[str, ...] = ()  # the dissolution profiles shown here (the release inputs, or the others)
    decisions: tuple[str, ...] = ()  # the decisions it holds
    checks: tuple[int, ...] = ()     # the room-wide checks shown here, on what they concern (indexes into `problems`)
    count: int = 0
    status: Literal["ok", "attention", "missing", "empty"] = "empty"
    finding: str = ""
    legacy: str = ""                 # the room's section whose status and finding it shows (an old address's)
    answers: tuple[str, ...] = ()    # the old addresses (?section=clinical) that open this section


class NeedValue(_B):
    """One side of a "two values" need: what Start holds or what the room holds, and who set it and when."""

    side: Literal["start", "room"]
    value: str
    by: str = ""
    at: str = ""


class NeedItem(_B):
    """One line of the Overview's "Needs you" (plan 2026-11-26 §9, slice 5d): what a person must write, decide, settle or
    check, with the one section where it is done."""

    id: str                          # question, decision:<id>, conflict:<key>, check:<code>:<owner>, brief:<decision>
                                     # (not_in_brief) or brief:<decision>:<path> (two_values)
    kind: Literal["question", "decision", "conflict", "check", "not_in_brief", "two_values"]
    title: str
    detail: str = ""
    section: str                     # the layout section that opens it
    severity: Severity = "warning"
    count: int = 1                   # the checks of one kind on one item, said once
    sources: tuple[Chip, ...] = ()
    decision: str = ""               # not_in_brief, two_values: the room decision it concerns
    path: str = ""                   # the brief field it concerns
    values: tuple[NeedValue, ...] = ()   # two_values: Start's and the room's
    takes: tuple[Literal["apply", "room", "start"], ...] = ()   # what a person may do with it
    seen: str = ""                   # the sha256 of what the item showed (its values, path, the paths it lists and the
                                     # records of each scenario among them), to refuse a stale take


class LayoutGroup(_B):
    id: str
    title: str
    meaning: str
    sections: tuple[LayoutSection, ...]
    status: Literal["ok", "attention", "missing", "empty"] = "empty"


class DataRoomView(_B):
    """The Data room of one project, as the page and the report show it."""

    rules: str
    files: tuple[FileView, ...] = ()
    question: QuestionCard | None = None
    question_confirmed: bool = False
    sections: tuple[Section, ...] = ()
    substance: tuple[Value, ...] = ()
    adme: tuple[Value, ...] = ()
    products: tuple[Value, ...] = ()
    composition: tuple[CompositionRow, ...] = ()
    solubility: tuple[SolubilityRow, ...] = ()
    absorption: tuple[LimitingStep, ...] = ()
    dissolution: tuple[DissolutionView, ...] = ()
    f2: tuple[F2View, ...] = ()
    studies: tuple[RoomStudy, ...] = ()
    # each study's analytes the model is not compared with (a metabolite, a labelled tracer), each viewed as a study is:
    # Supporting Evidence, never sent to the model
    other_analytes: tuple[RoomStudy, ...] = ()
    # the dose in both bases, salt and free base (R14); None when the delivery states no dose
    dose_card: DoseCard | None = None
    # the page in its groups: each section and what it shows, placed by code (`dataroom.layout`)
    layout: tuple[LayoutGroup, ...] = ()
    # what needs a person first, each opening where it is done (`dataroom.layout.needs_you`; slice 5d)
    needs_you: tuple[NeedItem, ...] = ()
    decisions: tuple[RoomDecision, ...] = ()
    requests: tuple[DataRequest, ...] = ()
    plan: tuple[PlanRow, ...] = ()
    inputs: tuple[InputRow, ...] = ()
    problems: tuple[Problem, ...] = ()
    # the science checks across a section's items, by section id (formulation, dissolution): what no one profile or
    # row holds (batches of a product tested by different methods; a functional excipient that differs)
    checks: dict[str, tuple[Problem, ...]] = Field(default_factory=dict)
    # what the question needs, from the requirement drafts (UNVERIFIED); None: no question card yet
    requirements: Requirements | None = None
    made_by: tuple[MadeBy, ...] = ()
    made_summary: str = ""
    # D-15 (T47): the studies whose values are left out of this view, each with why (`dataroom.withheld`)
    withheld: tuple[Withheld, ...] = ()


Value.model_rebuild()
