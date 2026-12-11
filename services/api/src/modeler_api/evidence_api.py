"""P2 literature evidence (plan §5.2, review layer L2a; T-44).

`POST /evidence:research` runs agent A2 in the background on the data plan's literature items (and the client items
flagged for a cross-check). A person can also propose a value by hand (the manual path, same checks and grade), or take
the published OSP model of the drug as a source. Every value not excluded flows into the inputs (D-27); a person keeps
one of conflicting values, checks a held one, or excludes one with a reason. Nothing is approved here: the one review is
at the MAP signature.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from modeler_api import agent_jobs, jobs
from modeler_api.audit_masks import evidence_mask
from modeler_api.compound_jobs import SOURCES_AGENT, CodeRunner, run_compound_job, run_research_job
from modeler_api.config import SettingsDep
from modeler_api.deps import Reader, StoreDep, Writer, blinded_sources, redact, version_view, workspace_for
from modeler_api.reference_models import TEMPLATES, model_name, snapshot
from modeler_api.responses import answers, envelope
from modeler_api.views.evidence import (
    EvidenceChoice,
    EvidenceCorrection,
    EvidenceItemView,
    EvidencePage,
    LiteratureRun,
    PublishedModelTaken,
    ResearchStart,
    ValueReused,
    ValueReusePage,
)
from modeler_intake.documents import DocumentError
from modeler_project import ArtifactKind, Workspace
from modeler_project.blinded_sources import BlindedSources
from modeler_project.brief import ProjectBrief
from modeler_project.dataset_register import (
    approve_overlay,
    datasets,
    decide_dataset,
    digitized_dataset,
    propose_dataset,
    set_study_facts,
)
from modeler_project.datasets import DatasetError, ObservedDataset, Origin, ReportedPK, Series, new_dataset_id
from modeler_project.documents import DocumentLibrary, document_record
from modeler_project.evidence import EvidenceItem, EvidenceState, Extraction, SourceRef, SourceType, new_id, review_flags
from modeler_project.evidence_register import (
    REGISTER_LITERATURE,
    EvidenceError,
    NotAllowed,
    access_requests,
    blocking,
    choose,
    correct,
    coverage,
    decide,
    fulfil_access,
    items,
    not_allowed,
    propose,
)
from modeler_project.inputs import refresh_inputs
from modeler_project.published_model import propose_published_model
from modeler_project.requirements import RequirementMatrix
from modeler_project.value_reuse import offer_view, reuse, same_drug
from modeler_storage.filestore import FileReadStore

router = APIRouter(prefix="/api/v1", tags=["evidence"])


def _brief_of(ws: Workspace) -> ProjectBrief | None:
    version = ws.latest(ArtifactKind.BRIEF, "main")
    return ProjectBrief.from_content(version.content) if version else None


def _refused(refusal: NotAllowed) -> HTTPException:
    """A value its parameter cannot take, as every route that lets one into the model refuses it: 422 NOT_ALLOWED with
    the names PK-Sim takes."""
    return HTTPException(status_code=422, detail={"code": "NOT_ALLOWED", "message": str(refusal),
                                                  "allowed": list(refusal.allowed)})


def _unless_allowed(ws: Workspace, evidence_id: str) -> None:
    """Refuse a value a person is about to let into the model (accepted, or kept as the one value of its parameter)
    when the model builder cannot take it: a binding partner that is not one of PK-Sim's names, from any source (a
    literature agent's proposal, a value corrected into bind.partner, one stored before the check). Checked here, on
    the person's routes, and not in `evidence_register.decide`: a signed delivery's landing accepts through it too, and
    a refusal there would stop a landing half written (its row on Inputs says the value cannot be built instead)."""
    version = ws.latest(ArtifactKind.EVIDENCE, evidence_id)
    if version is not None:
        item = EvidenceItem.from_content(version.content)
        if refused := not_allowed(item.target, item.value):
            raise _refused(refused)


def _openable(principal: Any, settings: Any) -> dict[str, str]:
    """The tenant's projects this person may open, by id, with their names (the Projects page's list)."""
    if not settings.read_root:
        return {}
    return {p["id"]: str(p.get("name") or p["id"]) for p in FileReadStore(settings.read_root).list_projects(principal.tenant_id)
            if p.get("id") and ("*" in principal.projects or p["id"] in principal.projects)}


def _matrix(ws: Workspace) -> tuple[Any, RequirementMatrix]:
    version = ws.latest(ArtifactKind.REQUIREMENTS, "main")
    if version is None:
        raise HTTPException(status_code=409, detail="this project has no data checklist yet: it is derived from the brief "
                                                    "at Start")
    return version, RequirementMatrix.from_content(version.content)


def _evidence_view(item: EvidenceItem, mask: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    """An item as read: the review flags recomputed on read, so items stored before a check existed show it too, and
    its value masked while its file or study is withheld (D-15, T72: `audit_masks.evidence_mask`)."""
    return mask({**item.model_dump(mode="json"), "flags": list(dict.fromkeys([*item.flags, *review_flags(item)]))})


def _dataset_view(ws: Workspace, dataset: ObservedDataset, hidden: BlindedSources) -> dict[str, Any]:
    """A dataset as the list shows it: its values withheld while its study is blinded (D-15), with why. Blinded by the
    rule every view of a study's values follows (`blinded_sources`: the project's list, or a study of its name the
    delivery blinds; final review round 6: the list alone left the points of a study the delivery blinds on its card,
    beside its sheet form's line saying they are withheld)."""
    content = redact(ws, ArtifactKind.DATASET, dataset.to_content(), hidden)
    return {**content, "blinded_why": hidden.dataset_why(content)} if content.get("blinded") else content


def _view(ws: Workspace) -> dict[str, Any]:
    matrix_version, matrix = _matrix(ws)
    evidence = items(ws)
    observed = datasets(ws)
    hidden = blinded_sources(ws)
    mask = evidence_mask(ws, hidden)
    rows = coverage(matrix, evidence, observed)
    register = ws.latest(ArtifactKind.EVIDENCE, REGISTER_LITERATURE)
    runs = [r for r in agent_jobs.project_runs(getattr(ws.store, "root", None), ws.tenant_id, ws.project_id)
            if r["agent"].startswith(("A2", "A3"))]
    return {
        "data_plan": {"version": matrix_version.version, "status": ws.status(matrix_version).value},
        "evidence": [_evidence_view(e, mask) for e in evidence],
        # D-15: external datasets' values are withheld until the MAP is signed (metadata kept for the split), each with why
        # its study is on the blinding list (round 5: the Every dataset line said only that it is blinded)
        "datasets": [_dataset_view(ws, d, hidden) for d in observed],
        "blinding": {"blinded": sorted({*hidden.listed, *(str(d.study.get("study_id")) for d in observed
                                                          if hidden.holds({"id": d.id, "study": d.study}))})},
        "coverage": [r.__dict__ | {"accepted": list(r.accepted), "proposed": list(r.proposed)} for r in rows],
        "blocking": [r.req_id for r in blocking(rows)],
        "access_requests": access_requests(ws),
        "register": version_view(ws, register, with_content=False) if register else None,
        # with the project, so an agent the company's data permissions refuse reads off here too, not only when it starts
        "agents": agent_jobs.agents_status("A2", ws=ws),
        "running": jobs.running(ws.store, ws.tenant_id, ws.project_id, "research"),
        "runs": [{k: r.get(k) for k in ("run_id", "agent", "status", "model", "started_at", "finished_at", "summary")}
                 for r in runs[:5]],
    }


@router.get("/projects/{project_id}/evidence", **answers(EvidencePage))
def get_evidence(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    return envelope(_view(workspace_for(project_id, principal, store)))


_RUN_KEYS = ("run_id", "agent", "status", "provider", "model", "started_at", "finished_at", "summary")


@router.get("/projects/{project_id}/literature-run", **answers(LiteratureRun))
def get_literature_run(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """Where the literature agent stands, for the Inputs page to show its progress while it searches (plan 2026-11-05
    §3.3), in place of "already running". Small, so the page can ask every few seconds."""
    ws = workspace_for(project_id, principal, store)
    root = getattr(ws.store, "root", None)
    runs = [r for r in agent_jobs.project_runs(root, ws.tenant_id, ws.project_id) if r["agent"].startswith(("A2", "A3"))]
    last = runs[0] if runs else None
    sources = next((r for r in runs if r["agent"] == SOURCES_AGENT), None)
    turns = proposed = 0
    if last is not None and root is not None:
        turns = sum(1 for s in agent_jobs.run_steps(root, last["run_id"]) if s.get("kind") == "model_turn")
        proposed = sum(1 for e in items(ws) if e.proposed_by == f"agent:{last['run_id']}")
    return envelope({"running": jobs.running(ws.store, ws.tenant_id, ws.project_id, "research"),
                     "run": {k: last.get(k) for k in _RUN_KEYS} if last else None, "turns": turns,
                     "max_turns": (last.get("budget") or {}).get("max_turns") if last else None, "proposed": proposed,
                     "sources": {k: sources.get(k) for k in _RUN_KEYS} if sources else None})


@router.post("/projects/{project_id}/evidence:research", status_code=202, **answers(ResearchStart))
def start_research(project_id: str, principal: Writer, store: StoreDep, agent: Literal["A2", "A3"] = "A2") -> dict[str, Any]:
    """Run the structured sources then A2 (values) or, with ``?agent=A3``, the observed-data agent, in the background.
    With agents off, the structured sources alone (code, no AI; plan 2026-11-05 §3.3)."""
    ws = workspace_for(project_id, principal, store)
    _matrix(ws)
    # through the company's data permissions: A2's and A3's tools read the project's library, the proposal included
    if agent == "A3":
        model = agent_jobs.require_project_model("agents are off: enter the evidence by hand (Add a value)", "A3", ws)
    else:
        model, problem = agent_jobs.project_model("A2", ws)
        if problem:
            raise HTTPException(status_code=409, detail=problem)

    def job() -> None:
        if agent == "A3":
            run_research_job(store, principal.tenant_id, project_id, model=model, agent=agent)
        else:
            run_compound_job(store, principal.tenant_id, project_id, model=model)

    jobs.start(store, principal.tenant_id, project_id, "research", job, by=principal.user_id, busy="a literature run is already in progress",
               name=f"research-{project_id}")
    shown = model or CodeRunner()
    return envelope({"started": True, "provider": shown.provider, "model": shown.model})


class PublishedModelRequest(BaseModel):
    template_id: str = Field(min_length=1)


@router.post("/projects/{project_id}/evidence:published-model", **answers(PublishedModelTaken))
def take_published_model(project_id: str, body: PublishedModelRequest, principal: Writer, store: StoreDep,
                         settings: SettingsDep) -> dict[str, Any]:
    """A published OSP model of the project's drug as a source (redesign §5, in place of the Quick start wizard): its
    values are proposed citing the model and its clinical datasets citing their publications; they flow in like any
    other source and rank below the client and the literature (D-32). A model of another drug is refused."""
    ws = workspace_for(project_id, principal, store)
    spec = TEMPLATES.get(body.template_id)
    if spec is None or "snapshot" not in spec:
        raise HTTPException(status_code=404, detail=f"no published model {body.template_id}")
    drug, model = _drug(ws), model_name(spec)
    if model.casefold() != drug.strip().casefold():
        raise HTTPException(status_code=422, detail=f"the published model is of {model}; this project's drug is {drug}")
    try:
        taken = propose_published_model(ws, snapshot(spec, settings), model=model, actor=principal.user_id,
                                        url=_MODEL_URL.format(model=model), mol_weight=_mol_weight(ws))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope({"template_id": body.template_id, "model": model, "values": taken.values, "datasets": taken.datasets,
                     "already": taken.already, "skipped": taken.skipped})


class ManualEvidence(BaseModel):
    req_id: str = Field(min_length=1)
    target: str = Field(min_length=1)
    value: float | str
    unit: str | None = None
    source_type: SourceType
    quote: str = ""
    doc_sha256: str | None = None
    page: int | None = None
    locator: str = ""
    title: str = ""
    authors: str = ""
    year: int | None = None
    doi: str | None = None
    pmid: str | None = None
    url: str | None = None
    conditions: dict[str, str] = Field(default_factory=dict)
    note: str = ""



def _not_withdrawn(library: DocumentLibrary, sha256: str) -> None:
    """A withdrawn document is no longer a source for new values (the document library, PR 2): restore it first."""
    if (withdrawn := library.entry(sha256).withdrawn) is not None:
        raise HTTPException(status_code=409, detail=f"the document was withdrawn ({withdrawn.reason}); "
                                                    "restore it in the Project Document Library to cite it")


@router.post("/projects/{project_id}/evidence", status_code=201, **answers(EvidenceItemView))
def add_evidence(project_id: str, body: ManualEvidence, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """The manual path: a person enters a value with its source. A quote from a stored document is checked verbatim."""
    from modeler_intake.citations import quote_appears_in, value_stated_in_quote

    ws = workspace_for(project_id, principal, store)
    _, matrix = _matrix(ws)
    requirement = matrix.get(body.req_id)
    if requirement is None:
        raise HTTPException(status_code=404, detail=f"no requirement {body.req_id}")
    # the parameter must be the item's own (its placeholder is settled in P4) or one the model uses (the reference
    # solubility's pH goes with REQ-phys.solubility.ref): a free name ("plasma protein binding") never reaches PK-Sim
    from modeler_project.inputs import allowed_values, target_problem, value_problem

    if body.target != requirement.target and (problem := target_problem(body.target)):
        raise HTTPException(status_code=422, detail=problem)
    # a parameter PK-Sim takes only by one of its names (the binding partner): any other value, a number or a name
    # written otherwise ("albumin"), would show in the inputs and then be refused by the model builder
    if problem := value_problem(body.target, body.value):
        raise _refused(NotAllowed(problem, allowed_values(body.target)))
    stated = None
    if body.doc_sha256:
        library = DocumentLibrary(ws)
        _not_withdrawn(library, body.doc_sha256)
        page = library.page_text(body.doc_sha256, body.page or 1)
        if page is None:
            raise HTTPException(status_code=422, detail="no such document page")
        if not quote_appears_in(page, body.quote):
            raise HTTPException(status_code=422, detail="the quote is not on that page (copy it exactly, ≥ 12 characters)")
        stated = value_stated_in_quote(float(body.value), body.quote) if isinstance(body.value, float) else None
    elif body.source_type not in (SourceType.ASSUMPTION, SourceType.PREDICTED) and not (body.doi or body.pmid or body.url):
        raise HTTPException(status_code=422, detail="cite the source: a stored document page, a DOI, a PMID or a URL")
    item = EvidenceItem(
        id=new_id(), req_id=body.req_id, target=body.target, value=body.value, unit=body.unit, source_type=body.source_type,
        source=SourceRef(doc_sha256=body.doc_sha256, page=body.page, locator=body.locator, title=body.title,
                         authors=body.authors, year=body.year, doi=body.doi, pmid=body.pmid, url=body.url),
        quote=body.quote, extraction=Extraction.MANUAL, conditions=body.conditions,
        purpose=requirement.purpose or "model_building", provider="CLIENT" if requirement.provider == "CLIENT" else "LITERATURE",
        note=body.note)
    stored = propose(ws, item, actor=principal.user_id, requirement=requirement, value_in_quote=stated)
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope(_evidence_view(stored, evidence_mask(ws)))


class Decision(BaseModel):
    state: Literal["ACCEPTED", "REJECTED", "PROPOSED"]
    reason: str = Field(min_length=1)
    value_pksim: float | None = None
    unit_pksim: str | None = None


@router.post("/projects/{project_id}/evidence/{evidence_id}:decide", **answers(EvidencePage))
def decide_evidence(project_id: str, evidence_id: str, body: Decision, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    if body.state == "ACCEPTED":
        _unless_allowed(ws, evidence_id)
    try:
        decide(ws, evidence_id, state=EvidenceState(body.state), reason=body.reason, by=principal.user_id,
               value_pksim=body.value_pksim, unit_pksim=body.unit_pksim)
    except EvidenceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope(_view(ws))


class ChooseRequest(BaseModel):
    reason: str = Field(min_length=1)


@router.post("/projects/{project_id}/evidence/{evidence_id}:choose", **answers(EvidenceChoice))
def choose_evidence(project_id: str, evidence_id: str, body: ChooseRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Keep this value for its parameter: the other accepted values of the same target are rejected with the reason."""
    ws = workspace_for(project_id, principal, store)
    _unless_allowed(ws, evidence_id)
    try:
        rejected = choose(ws, evidence_id, reason=body.reason, by=principal.user_id)
    except EvidenceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope({"rejected": rejected, **_view(ws)})


class CorrectionRequest(BaseModel):
    target: str | None = None
    conditions: dict[str, str] = Field(default_factory=dict)
    value: float | None = None          # a number the quote states, for a value filed as a sentence
    unit: str | None = None
    reason: str = Field(min_length=1)


@router.post("/projects/{project_id}/evidence/{evidence_id}:correct", **answers(EvidenceCorrection))
def correct_evidence(project_id: str, evidence_id: str, body: CorrectionRequest, principal: Writer,
                     store: StoreDep) -> dict[str, Any]:
    """Correct the parameter a value is for, or its conditions: a corrected copy replaces it (the original is kept,
    rejected, pointing at the copy)."""
    ws = workspace_for(project_id, principal, store)
    try:
        corrected = correct(ws, evidence_id, reason=body.reason, by=principal.user_id, target=body.target,
                            conditions=body.conditions, value=body.value, unit=body.unit)
    except NotAllowed as exc:
        raise _refused(exc) from exc
    except EvidenceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope({"corrected": _evidence_view(corrected, evidence_mask(ws)), **_view(ws)})


@router.post("/projects/{project_id}/access-requests/{request_id}:fulfil", **answers(EvidencePage))
async def fulfil_request(project_id: str, request_id: str, principal: Writer, store: StoreDep,
                         file: Annotated[UploadFile, File()], note: Annotated[str, Form()] = "") -> dict[str, Any]:
    """A person supplies the paper the agent asked for; it is stored as a citable document."""
    ws = workspace_for(project_id, principal, store)
    try:
        doc = DocumentLibrary(ws).add(await file.read(), file.filename or "paper.pdf", role="paper", by=principal.user_id,
                                      note=note or f"supplied for {request_id}")
        fulfil_access(ws, request_id, doc_sha256=document_record(doc).sha256, by=principal.user_id)
    except (DocumentError, EvidenceError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return envelope(_view(ws))


# --- observed datasets (T-45) --------------------------------------------------------------------------------


class DatasetBody(BaseModel):
    kind: Literal["profile", "pk_parameters"] = "profile"
    study: dict[str, Any]
    analyte: str = "parent"
    matrix: str = "plasma"
    time_unit: str = "h"
    unit: str = "ng/ml"
    series: list[Series] = Field(default_factory=list)
    reported: list[ReportedPK] = Field(default_factory=list)
    origin: Literal["CLIENT", "LITERATURE", "OSP_LIBRARY", "SYNTHETIC", "ILLUSTRATIVE"] = "LITERATURE"
    source: SourceRef = Field(default_factory=SourceRef)
    quote: str = ""
    purpose: str = "model_building"
    note: str = ""
    # D-29: demographics in `study`, or the explicit choice of the healthy adult default
    demographics_choice: Literal["entered", "healthy_adult_default"] | None = None


# the OSP library's repository of each published model (`Open-Systems-Pharmacology/<Drug>-Model`)
_MODEL_URL = "https://github.com/Open-Systems-Pharmacology/{model}-Model"


def _drug(ws: Workspace) -> str:
    brief = ws.latest(ArtifactKind.BRIEF, "main")
    return ProjectBrief.from_content(brief.content).drug_name if brief else ""


def _mol_weight(ws: Workspace) -> float | None:
    brief = ws.latest(ArtifactKind.BRIEF, "main")
    if brief is None:
        return None
    value = ProjectBrief.from_content(brief.content).value("drug.mw_free_base")
    return float(value) if value else None


@router.post("/projects/{project_id}/datasets", status_code=201, **answers(ObservedDataset))
def add_dataset(project_id: str, body: DatasetBody, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """The manual path for observed data (typed from a table or a report). Its origin says what it is: synthetic or
    illustrative data are accepted for software checks but can never pass a gate (plan §9.4)."""
    ws = workspace_for(project_id, principal, store)
    if body.origin in ("CLIENT", "LITERATURE") and not (body.source.doc_sha256 or body.source.doi or body.source.pmid
                                                         or body.source.url or body.source.title):
        raise HTTPException(status_code=422, detail="cite the source of the data (document, DOI, PMID, URL or title)")
    dataset = ObservedDataset(
        id=new_dataset_id(), kind=body.kind, study=body.study, analyte=body.analyte, matrix=body.matrix,
        time_unit=body.time_unit, unit=body.unit, series=tuple(body.series), reported=tuple(body.reported),
        origin=Origin(body.origin), extraction="MANUAL", source=body.source, quote=body.quote, purpose=body.purpose,
        provider="CLIENT" if body.origin == "CLIENT" else "LITERATURE", note=body.note,
        demographics_choice=body.demographics_choice or ("entered" if body.study.get("demographics") else None))
    try:
        stored = propose_dataset(ws, dataset, actor=principal.user_id, mol_weight=_mol_weight(ws))
    except (DatasetError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope(stored.to_content())


class DigitizeBody(BaseModel):
    study: dict[str, Any]
    doc_sha256: str
    page: int = Field(ge=1)
    locator: str = ""
    calibration: dict[str, dict[str, Any]]
    pixels: dict[str, list[tuple[float, float]]]
    time_unit: str = "h"
    unit: str = "ng/ml"
    statistic: Literal["individual", "arithmetic_mean", "geometric_mean", "median"] = "arithmetic_mean"
    n: int | None = None
    purpose: str = "model_building"
    title: str = ""
    doi: str | None = None
    crop: tuple[float, float, float, float] | None = None    # the page region the figure was digitized in (fractions)
    scale: float | None = Field(default=None, gt=0)          # the render scale of that view


@router.post("/projects/{project_id}/datasets:digitize", status_code=201, **answers(ObservedDataset))
def digitize_dataset(project_id: str, body: DigitizeBody, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """A figure digitized by a person: the server maps the picked pixels with the calibration (no client arithmetic)."""
    from pbpk_domain.digitize import CalibrationError

    ws = workspace_for(project_id, principal, store)
    library = DocumentLibrary(ws)
    if library.by_sha(body.doc_sha256) is None:
        raise HTTPException(status_code=404, detail="no such document")
    _not_withdrawn(library, body.doc_sha256)
    try:
        dataset = digitized_dataset(study={**body.study, "n_timepoints": body.study.get("n_timepoints") or
                                           max((len(p) for p in body.pixels.values()), default=1)},
                                    doc_sha256=body.doc_sha256, page=body.page, locator=body.locator,
                                    calibration=body.calibration, pixels=body.pixels, time_unit=body.time_unit,
                                    unit=body.unit, statistic=body.statistic, n=body.n,
                                    source=SourceRef(title=body.title, doi=body.doi), purpose=body.purpose,
                                    crop=body.crop, scale=body.scale)
        stored = propose_dataset(ws, dataset, actor=principal.user_id, mol_weight=_mol_weight(ws))
    except (CalibrationError, DatasetError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope(stored.to_content())


class StudyFacts(BaseModel):
    changes: dict[str, Any] = Field(default_factory=dict)   # study facts to set (None clears one); the id stays
    demographics_choice: Literal["entered", "healthy_adult_default"] | None = None
    # the Data room's proposals (D1; plan 2026-11-26 §9, slice 5b): those taken as they are, and the meal template
    confirm: list[Literal["population", "sex", "meal"]] = Field(default_factory=list)
    meal_template: str | None = None


@router.post("/projects/{project_id}/datasets/{dataset_id}:study", **answers(ObservedDataset))
def set_dataset_study(project_id: str, dataset_id: str, body: StudyFacts, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """A study's facts: the multiple-dose regimen, the demographics or the explicit healthy adult default (D-29), and
    the Data room's proposals confirmed or changed (D1), with no reason asked (D-27; the audit keeps before and after).
    The inputs are assembled again."""
    ws = workspace_for(project_id, principal, store)
    if not body.changes and body.demographics_choice is None and not body.confirm and body.meal_template is None:
        raise HTTPException(status_code=422, detail="give the facts to change, the demographics choice, or what to confirm")
    try:
        updated = set_study_facts(ws, dataset_id, changes=body.changes, demographics_choice=body.demographics_choice,
                                  confirm=body.confirm, meal_template=body.meal_template, by=principal.user_id)
    except DatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope(updated.to_content())


@router.post("/projects/{project_id}/datasets/{dataset_id}:overlay", **answers(ObservedDataset))
def approve_dataset_overlay(project_id: str, dataset_id: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    try:
        updated = approve_overlay(ws, dataset_id, by=principal.user_id)
    except DatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope(updated.to_content())


@router.post("/projects/{project_id}/datasets/{dataset_id}:decide", **answers(EvidencePage))
def decide_on_dataset(project_id: str, dataset_id: str, body: Decision, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    try:
        decide_dataset(ws, dataset_id, state=EvidenceState(body.state), reason=body.reason, by=principal.user_id)
    except DatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope(_view(ws))


@router.get("/projects/{project_id}/value-reuse", **answers(ValueReusePage))
def get_value_reuse(project_id: str, principal: Reader, store: StoreDep, settings: SettingsDep) -> dict[str, Any]:
    """The person's other projects of the same drug and what each found that this project does not hold yet (plan
    2026-11-05 §3.3): literature and public-source values only."""
    ws = workspace_for(project_id, principal, store)
    mine, offers = _brief_of(ws), []
    for pid, name in _openable(principal, settings).items():
        other = Workspace(store, principal.tenant_id, pid)
        if pid != project_id and same_drug(mine, _brief_of(other)) and (offer := offer_view(ws, other, name=name)):
            offers.append(offer)
    return envelope({"offers": offers})


class ReuseRequest(BaseModel):
    project_id: str = Field(min_length=1)          # the other project whose values the person chooses to reuse


@router.post("/projects/{project_id}/value-reuse", **answers(ValueReused))
def post_value_reuse(project_id: str, body: ReuseRequest, principal: Writer, store: StoreDep,
                     settings: SettingsDep) -> dict[str, Any]:
    """Reuse here, with the person's consent (this call), the values another project of the same drug found: each
    proposed anew with its source and quote, its document copied, to decide like any value."""
    ws = workspace_for(project_id, principal, store)
    names = _openable(principal, settings)
    if body.project_id == project_id or body.project_id not in names:
        raise HTTPException(status_code=404, detail="no other project of yours with that id")
    other = workspace_for(body.project_id, principal, store)
    if not same_drug(_brief_of(ws), _brief_of(other)):
        raise HTTPException(status_code=409, detail="that project is about another drug: its values are not reused here")
    _version, matrix = _matrix(ws)
    ids = reuse(ws, other, project_name=names[body.project_id], by=principal.user_id,
                requirements={r.req_id: r for r in matrix.items})
    refresh_inputs(ws, by=principal.user_id)   # the inputs follow every change (redesign §3.2)
    return envelope({"reused": len(ids), "ids": ids})
