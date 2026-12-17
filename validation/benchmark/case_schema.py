"""Schema for an FS benchmark case folder (case.yaml and criteria.yaml). Self-contained: pydantic only, no product package.

Layout and field names follow docs/research/fitting-patterns/cases/README.md. Values stay as published (free text, numbers
with units as reported); nothing here maps them to PK-Sim names."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SHA256 = re.compile(r"^[0-9a-f]{64}$")
# C001-drug-theme: a published-paper case; O101-drug-theme: a tier-1 OSP library re-fit case (FS-05).
# The tier-1 series was T1nn until 2026-12-17; it is O1nn so that T-ids mean tracker tasks only.
CASE_ID = re.compile(r"^(C\d{3}|O1\d{2})-[a-z0-9]+(-[a-z0-9]+)*$")


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Ref(_Frozen):
    """Where in the supplied sources a value comes from. At least one of page / figure / table / supplement."""

    source: str | None = Field(default=None, description="file under sources/ (optional when the case has one source)")
    page: int | str | None = None
    figure: str | None = None
    table: str | None = None
    supplement: str | None = None

    @model_validator(mode="after")
    def _located(self) -> Ref:
        parts = (self.page, self.figure, self.table, self.supplement)
        if not any(p is not None and str(p).strip() for p in parts):
            raise ValueError("a reference needs a page, figure, table or supplement")
        return self


class Citation(_Frozen):
    title: str
    doi: str | None = None
    pmid: str | None = None
    url: str | None = Field(default=None, description="a model repository (tier 1: the OSP library model), when no doi / pmid")
    supplement_refs: list[str] = []

    @model_validator(mode="after")
    def _identified(self) -> Citation:
        if not (self.doi or self.pmid or self.url):
            raise ValueError("citation needs a doi, a pmid or a url")
        return self


# The scenario columns of docs/plans/FS_FITTING_STRATEGIST.md "Owner direction" (coverage matrix); any other tag fails.
SCENARIOS = (
    "no-IV", "IR/XR", "particle-size/dissolution", "food", "DDI-inhibition", "DDI-induction", "PGx", "renal", "hepatic",
    "paediatric", "other-special-population", "prodrug", "metabolite", "transporter", "nonlinear", "EHC",
)
Scenario = Literal[
    "no-IV", "IR/XR", "particle-size/dissolution", "food", "DDI-inhibition", "DDI-induction", "PGx", "renal", "hepatic",
    "paediatric", "other-special-population", "prodrug", "metabolite", "transporter", "nonlinear", "EHC",
]
NOT_STATED = "not stated"


class SourcedText(_Frozen):
    """Text as the source states it, with its page; the text "not stated" needs no reference."""

    text: str
    ref: Ref | None = None

    @model_validator(mode="after")
    def _sourced(self) -> SourcedText:
        if not self.text.strip():
            raise ValueError('text is empty (write "not stated" when the source does not say)')
        if self.text.strip().lower() != NOT_STATED and self.ref is None:
            raise ValueError('a stated text needs a ref (page / figure / table / supplement); "not stated" needs none')
        return self


class Question(_Frozen):
    text: str
    context_of_use: str
    ref: Ref


class Drug(_Frozen):
    name: str
    role: Literal["victim", "perpetrator", "metabolite", "single"]
    modality: str = "small molecule"


class Study(_Frozen):
    id: str
    design: str
    dose_regimen: str
    route: str
    formulation: str
    food: str
    population: str
    sampling: str
    assay_lloq: str
    summary: Literal["mean", "individual"]
    sd: str
    ref: Ref


class DataFile(_Frozen):
    file: str = Field(description="name of a CSV under data/")
    study_id: str
    origin: Literal["figure", "table", "supplement", "digitized"]
    units: str
    ref: Ref


class EvidenceRoles(_Frozen):
    development: list[str]
    evaluation: list[str]
    not_determinable: list[str] = Field(default=[], description="studies whose role the source does not state (tier 1)")


class ModelInput(_Frozen):
    name: str
    value: str
    unit: str
    ref: Ref


class Extraction(_Frozen):
    extracted_by: str
    extracted_on: date
    status: Literal["UNVERIFIED", "CONFIRMED"]
    confirmed_by: str | None = None
    confirmed_on: date | None = None

    @model_validator(mode="after")
    def _confirmation(self) -> Extraction:
        confirmed = self.status == "CONFIRMED"
        if confirmed and not (self.confirmed_by and self.confirmed_on):
            raise ValueError("status CONFIRMED needs confirmed_by and confirmed_on")
        if not confirmed and (self.confirmed_by or self.confirmed_on):
            raise ValueError("confirmed_by / confirmed_on only with status CONFIRMED")
        return self


class CriteriaChange(_Frozen):
    new_sha256: str
    approved_by: str
    approved_on: date
    reason: str

    @model_validator(mode="after")
    def _hash(self) -> CriteriaChange:
        if not SHA256.match(self.new_sha256):
            raise ValueError("new_sha256 must be 64 lowercase hex characters")
        return self


class Case(_Frozen):
    id: str
    split: Literal["development", "evaluation"]
    tier: Literal[1, 2]
    origin: Literal["published", "generated"] = Field(description="generated = product test case, scored separately")
    objective: SourcedText
    why_pbpk: SourcedText
    scenarios: list[Scenario] = []
    citation: Citation
    question: Question
    drugs: list[Drug] = Field(min_length=1)
    hard_case_tags: list[str] = []
    studies: list[Study] = Field(min_length=1)
    data: list[DataFile] = Field(min_length=1)
    evidence_roles: EvidenceRoles
    model_inputs: list[ModelInput] = []
    extraction: Extraction
    criteria_changes: list[CriteriaChange] = []

    @model_validator(mode="after")
    def _consistent(self) -> Case:
        if not CASE_ID.match(self.id):
            raise ValueError(f"id {self.id!r} must look like C001-drug-theme (or O101-drug-theme for tier 1)")
        if self.id.startswith("O") and self.tier != 1:
            raise ValueError(f"id {self.id!r} is a tier-1 id (O1nn) but tier is {self.tier}; an O1nn case must be tier 1")
        ids = [s.id for s in self.studies]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate study id")
        known = set(ids)
        for d in self.data:
            if d.study_id not in known:
                raise ValueError(f"data {d.file}: unknown study {d.study_id}")
        files = [d.file for d in self.data]
        for f in files:
            if "/" in f or "\\" in f or not f.endswith(".csv"):
                raise ValueError(f"data file {f!r} must be a bare *.csv name under data/")
        if len(set(files)) != len(files):
            raise ValueError("a data file is listed twice")
        roles = self.evidence_roles
        for role in ("development", "evaluation", "not_determinable"):
            for sid in getattr(roles, role):
                if sid not in known:
                    raise ValueError(f"evidence_roles.{role}: unknown study {sid}")
        if known - set(roles.development) - set(roles.evaluation) - set(roles.not_determinable):
            raise ValueError("every study needs an evidence role (development, evaluation or not_determinable)")
        lists = (set(roles.development), set(roles.evaluation), set(roles.not_determinable))
        if any(a & b for i, a in enumerate(lists) for b in lists[i + 1:]):
            raise ValueError("a study can have only one evidence role (development, evaluation or not_determinable)")
        return self


class ExposureCriterion(_Frozen):
    study_id: str
    auc_ratio: tuple[float, float] = Field(description="allowed predicted/observed AUC range, e.g. (0.8, 1.25)")
    cmax_ratio: tuple[float, float]
    gmfe_max: float | None = Field(default=None, gt=1.0, description="profile-level GMFE limit")
    pe_limit_pct: float | None = Field(
        default=None, gt=0, lt=100,
        description="owner's acceptance (2026-12-11, FS-28): |prediction error| of AUC and Cmax strictly below this "
                    "percentage; at the limit it fails (10 % -> 9.9 % passes, 10.0 % fails)")

    @model_validator(mode="after")
    def _ordered(self) -> ExposureCriterion:
        for lo, hi in (self.auc_ratio, self.cmax_ratio):
            if not 0 < lo <= 1 <= hi:
                raise ValueError("ratio limits must satisfy 0 < low <= 1 <= high")
        if self.gmfe_max is None and self.pe_limit_pct is None:
            raise ValueError("a profile criterion is required: gmfe_max, or pe_limit_pct (the owner's |PE| rule)")
        if self.pe_limit_pct is not None:
            lim = self.pe_limit_pct / 100
            for name, (lo, hi) in (("auc_ratio", self.auc_ratio), ("cmax_ratio", self.cmax_ratio)):
                if abs(lo - (1 - lim)) > 1e-12 or abs(hi - (1 + lim)) > 1e-12:
                    raise ValueError(f"{name} must be [{1 - lim:g}, {1 + lim:g}] to match pe_limit_pct {self.pe_limit_pct:g}")
        return self


class MechanismCriterion(_Frozen):
    statement: str = Field(description="the mechanism the paper reaches")
    defensible_alternatives: list[str] = []


class PlausibilityCriterion(_Frozen):
    ranges: list[str] = Field(description="physiological / measured ranges fitted values must stay inside, as free text")
    unexplained_bound_hits_allowed: int = Field(default=0, ge=0)


class Criteria(_Frozen):
    case_id: str
    exposure: list[ExposureCriterion] = Field(min_length=1)
    mechanism: list[MechanismCriterion] = Field(min_length=1)
    plausibility: PlausibilityCriterion
    evaluation_predicted_not_fitted: bool
    decision_record_required: bool
