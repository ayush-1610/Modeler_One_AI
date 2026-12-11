"""Answers of `read_api` and `write_api` on the API-owned records: projects, a compound's CPF view, observed studies,
the agents' parameter proposals (phase 9c; no screen reads them since the review inbox went, R-B13).

A project and a proposal are the read model's own records (`modeler_storage.records`), which their writers build
through; a study row is the upload's shape (`modeler_api.studies.StudyUpload`) as stored for the project.
"""

from __future__ import annotations

from typing import Literal

from pydantic import ConfigDict

from modeler_api.studies import ObservedProfile, StudyUpload
from modeler_api.views.common import Number, View
from modeler_api.views.project import StepRow
from modeler_storage.records import ProjectRecord, ProposalRecord


class ArchivedView(View):
    """Who archived a project, when and why (page review 1: archived projects are hidden, never erased)."""

    by: str
    at: str
    reason: str


class ProjectListItem(ProjectRecord):
    archived: ArchivedView | None = None
    # only with `?with=steps` / `?with=owner` (the redesign's R-N03); absent otherwise
    steps: list[StepRow] | None = None
    # with `?with=steps` (T92, I-1): the ICH M15 model risk a person rated, the plan's once it exists, else the brief's
    # `acceptance.tier`; null when no one rated it. Not `risk`, which the record fills with "medium" when unrated.
    model_risk: str | None = None
    owner: str | None = None             # the owner's id (`GET /me`'s `user_id` when it is this person)
    owner_name: str | None = None


class Projects(View):
    projects: list[ProjectListItem]


class ProjectArchiveState(View):
    project_id: str
    archived: ArchivedView | None


class CpfParameterRow(View):
    id: str
    value: str | None                       # shown as entered (`str(value)`)
    unit: str | None
    status: str                             # lower case: fixed, fitted, predicted, missing …
    source: str
    reference: str
    fittableStages: list[str]


class CpfView(View):
    """`cpf_view.project_cpf_view`: the compound screen's parameter rows and the S0 completeness."""

    compound: str
    version: int
    completeness: Number
    ready: bool
    missing: list[str]
    parameters: list[CpfParameterRow]


class StudyRow(StudyUpload):
    """An observed study as stored for the project. D-15: a blinded external study comes without its profile."""

    model_config = ConfigDict(extra="forbid")

    project: str
    profile: ObservedProfile | None = None   # type: ignore[assignment]
    blinded: bool = False
    # where it comes from: uploaded for the campaign path (`POST .../studies`), or the study catalog Inputs assembles
    # from the confirmed data (what a signed plan stages); absent: uploaded
    source: Literal["upload", "inputs"] = "upload"


class Studies(View):
    studies: list[StudyRow]


class Proposals(View):
    proposals: list[ProposalRecord]


class SystemCompound(View):
    compound: str
    role: str                               # parent | metabolite
    has_cpf: bool


class SystemFormation(View):
    """A process of `compound` that forms `metabolite` (the published model's `Metabolite` link)."""

    compound: str
    metabolite: str
    process: str                            # internal name : molecule
    data_source: str


class SystemAnalyte(View):
    """What a study can measure, and where MS-01 v1.3 judges it (§6.5)."""

    name: str
    kind: str                               # compound | observer
    informs: list[str]                      # the compounds whose parameters its studies inform (none: not evaluated)
    judged_at: list[str]                    # the stages that gate it
    note: str = ""                          # why it is not evaluated, when it is not


class SystemDetail(View):
    name: str
    fitted: str                             # the parent a campaign's CPF is (the system's first parent)
    compounds: list[SystemCompound]
    formation: list[SystemFormation]
    products: dict[str, dict[str, Number]]  # product -> {dosed compound: dose fraction}
    analytes: list[SystemAnalyte]
    sha256: str | None                      # None until every compound has its CPF
    problem: str = ""                       # why the system cannot be assembled yet


class ProjectSystem(View):
    """`GET /projects/{id}/system`: the project's model system, or none for a single compound. `links` is the stored
    document a client edits and puts back (`PUT /projects/{id}/system`)."""

    system: SystemDetail | None
    links: dict[str, object] | None

