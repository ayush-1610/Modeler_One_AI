"""P0 initiate and P1 Project Brief (plan §5.2, review layer L1; task T-41).

P0: ``POST /projects:initiate`` takes the drug name, optional context, the technical proposal (any number of PDF,
Word, Markdown, text, CSV or Excel files) and the client's data files, in one upload. It creates the project, stores
every proposal file as a DOCUMENT artifact with quotable pages, writes the brief's first version (the drug name as
entered, everything else missing), reads the client's files into Inputs as an upload there would, and starts the
extraction. Extraction resolves the drug's identity (PubChem, RDKit cross-check) and, when an LLM provider is
configured (D-16), runs agent A1, whose every value is checked by code before it enters the brief. Without a
provider the brief is filled by hand on the same page: every step has a manual path.

P1: the brief is edited field by field, and questions are answered or accepted as limitations. Nothing is approved
(D-27): the one review is the MAP signature in Review & sign.

Start (redesign §3.1, D-27): no edit asks why (the record keeps who and when, the audit the value before and after),
the data plan follows every saved brief with no button, and the answer carries what Start still needs: the scope gates
(D-28) and the ICH M15 model risk, whose tier must lie in the range its two ratings admit.

From the Data room (plan 2026-11-24 §7, phase 4): ``POST /projects/{id}/brief:from-dataroom`` drafts what the room's
confirmed question card and studies state (`brief_from_room`), and the brief page says where Start's own word differs
from the card (advice, never a block).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from modeler_api import agent_jobs, dataroom_runs, intake_pipeline_jobs, jobs
from modeler_api.audit_masks import brief_changes, withheld_files, without_withheld_cites
from modeler_api.auth import Principal, require_project
from modeler_api.compound_jobs import start_compound_job
from modeler_api.config import SettingsDep
from modeler_api.deps import (
    Reader,
    StoreDep,
    Writer,
    blinded_sources,
    file_tag_view,
    impact_view,
    relates_to_form,
    tags_form,
    version_view,
    workspace_for,
)
from modeler_api.intake_jobs import READ_ROLES, ingest_for_reading, read_later
from modeler_api.memberships import record_creator
from modeler_api.platform_settings import AGENTS
from modeler_api.responses import answers, envelope
from modeler_api.views.brief import (
    AgentRunDetail,
    AgentRunList,
    BriefImpact,
    BriefPage,
    DocumentFigures,
    DocumentPage,
    Documents,
    DocumentsAdded,
    ExtractionStart,
    LibraryEntryView,
    LibraryPage,
    ProjectStarted,
    RoomFilled,
)
from modeler_intake.documents import DocumentError, extract_document
from modeler_intake.file_tags import TagKind
from modeler_intake.source import zip_members
from modeler_intake.source.archive import is_zip_name
from modeler_project import ArtifactKind, ProjectStore, Workspace, intake_decisions
from modeler_project.blinded_sources import BlindedSources
from modeler_project.brief import (
    APPLICATIONS,
    DEFAULT_INTERNAL_TARGET_PE,
    BriefPathError,
    FieldStatus,
    ProjectBrief,
    admitted_tiers,
    catalog,
    empty_brief,
    rating_disagreements,
    remove_item,
    risk_check,
    validate_brief,
)
from modeler_project.brief_from_room import RoomError, draft_brief_from_room
from modeler_project.brief_ops import BRIEF_ID, EditError, edit_field, locked, resolve_identity, save_brief, summary
from modeler_project.client_data import ingest
from modeler_project.data_plan import refresh_data_plan
from modeler_project.dataroom import SWITCH_WORDS, DataRoomStore
from modeler_project.documents import DocumentLibrary, LibraryEntry, LibraryError, document_record
from modeler_project.evidence import SourceType
from modeler_project.evidence_register import items as evidence_items
from modeler_project.feasibility import pathway_suggestions, pathways_not_named, scope_gates
from modeler_project.library import library_rows
from modeler_project.plan import application_label
from modeler_project.requirements import RequirementMatrix, application_additions, client_request
from modeler_project.risk_draft import draft_risk
from modeler_project.room_basis import RoomBasis, room_basis
from modeler_project.start_drafts import read_for_start, sentences
from modeler_project.steps import room_advice, start_issues, start_problems
from modeler_storage.filestore import FileReadStore, FileWriteStore
from modeler_storage.records import ProjectRecord
from pbpk_domain.acceptance import load_acceptance_ruleset, loosest_internal_target

router = APIRouter(prefix="/api/v1", tags=["brief"])



def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or f"project-{uuid.uuid4().hex[:8]}"


def _file_stores(settings: SettingsDep) -> tuple[FileReadStore, FileWriteStore]:
    if not settings.read_root:
        raise HTTPException(status_code=503, detail="Storage is not configured. Set MODELER_READ_ROOT.")
    return FileReadStore(settings.read_root), FileWriteStore(settings.read_root)


ProjectsDep = Annotated[tuple[FileReadStore, FileWriteStore], Depends(_file_stores)]


def _brief(ws: Workspace) -> ProjectBrief | None:
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    return ProjectBrief.from_content(version.content) if version else None


def _document_refs(ws: Workspace):
    return [v.ref for v in ws.list(ArtifactKind.DOCUMENT)]


def _document_view(version, *, withdrawn: bool = False, hidden: BlindedSources | None = None) -> dict[str, Any]:
    c = document_record(version)
    by = hidden.studies(c.sha256) if hidden is not None else []
    return {"id": version.id, "sha256": c.sha256, "name": c.name, "kind": c.kind, "role": c.role, "n_pages": c.n_pages,
            "size_bytes": c.size_bytes, "warnings": list(c.warnings), "uploaded_at": version.created_at.isoformat(),
            "uploaded_by": version.created_by, "withdrawn": withdrawn,
            "blinded": hidden is not None and hidden.file(c.sha256), "blinded_by": by}


# --- extraction (identity + agent A1), in the background ------------------------------------------------------


def _merge_agent_result(latest: ProjectBrief, produced: ProjectBrief, paths: list[str]) -> ProjectBrief:
    """Apply the agent's accepted fields onto the latest brief, skipping any a person locked meanwhile."""
    from modeler_project.brief import set_record

    merged = latest
    for path in dict.fromkeys(paths):
        if locked(merged, path):
            continue
        try:
            merged = set_record(merged, path, produced.get(path))
        except BriefPathError:
            continue
    known = {(q.field, q.question) for q in merged.questions}
    extra = tuple(q for q in produced.questions if (q.field, q.question) not in known)
    return merged.model_copy(update={"questions": (*merged.questions, *extra)})


def _a1_reason(status: str, failure: str, error: str, turns: int, accepted: int, rejected: int, raised: int, *,
               left: int = 0, run_id: str = "") -> str:
    """What A1's run did, as the brief version it leads to says it (plan 2026-11-28-one-journey P22, the audit's J-11: a
    run refused at its first call read "extracted by A1"). `status`, `failure` and `error` are the general read's;
    `turns` the run's in all (the general read, its short passes and the ICH M15 draft); `raised` the questions A1 raised
    (`mark_missing`) that the version holds; `left` the accepted fields the version does not hold from A1, a person
    having set them while A1 read. `run_id`: named when the version is not the run's own (it holds no field and no
    question of A1's, so its author is `system`), so the trail still leads to the run."""
    who = f"A1 run {run_id}" if run_id else "A1"
    counts = f"{accepted} {'field' if accepted == 1 else 'fields'} accepted, {rejected} rejected" + (
        f", {raised} {'question' if raised == 1 else 'questions'} raised" if raised else "")
    spent = f"{turns} {'turn' if turns == 1 else 'turns'}"
    # P22's second review: a field a person set during the run is theirs in the version, not A1's
    kept = (f"; {left} of the accepted not kept: a person changed {'it' if left == 1 else 'them'} during the run"
            if left else "")
    if status == "COMPLETED":
        return f"extracted by {who} ({counts})" + kept
    if status == "INCOMPLETE":
        # the general read's own words: its turn limit ("stopped after N turns") or the loop's stop on a model repeating
        # the same calls (`llm.REPEAT_LIMIT`), long before the limit
        return (f"read in part by {who}: its general read stopped before it finished ({error or 'no reason given'}); "
                f"{spent} in all, {counts}") + kept
    why = f"{SWITCH_WORDS[failure]} ({failure})" if failure in SWITCH_WORDS else failure or "the model could not be used"
    return (f"{who} failed after {spent}: {why}; "
            + (f"{counts} before it stopped" if accepted or rejected or raised else "nothing from A1")) + kept


def _a1_version(merged: ProjectBrief, run: Any, outcome: Any, turns: int) -> tuple[str, str]:
    """Who the brief version A1's run leads to is by, and what its reason says of the run (P22, the audit's J-11): the
    run (`agent:<run>`) when the version holds a field or a question of A1's, each with A1 as its author; else `system`,
    its reason naming the run. Read from the version as merged, not from the run's outcome: a field a person set while A1
    read stays the person's, and is not A1's in the version (P22's second review)."""
    kept = sum(1 for a in outcome.accepted if merged.get(a["path"]).by == run.actor)
    raised = sum(1 for q in merged.questions if q.raised_by == run.actor)
    gave = kept > 0 or raised > 0
    return run.actor if gave else "system", _a1_reason(
        outcome.status, outcome.failure, outcome.error, turns, len(outcome.accepted), len(outcome.rejected), raised,
        left=len(outcome.accepted) - kept, run_id="" if gave else run.run_id)


def run_extraction(store: ProjectStore, tenant_id: str, project_id: str, *, by: str, context_note: str = "",
                   model=None, fetch_identity=None, max_turns: int = 80) -> dict[str, Any]:
    """Resolve identity and (with a model) run A1; commit the result as the brief's next version. Returns a summary."""
    from modeler_project.identity import fetch_pubchem

    ws = Workspace(store, tenant_id, project_id)
    library = DocumentLibrary(ws, for_agents=True)   # A1 does not see the documents a person withdrew
    start = _brief(ws)
    if start is None:
        raise RuntimeError("no brief to extract into")

    def store_record(record) -> str:
        return document_record(library.add_text(record.text, f"pubchem-{_slug(record.query)}.txt",
                                                role="retrieved_record", by="system")).sha256

    brief, notes = resolve_identity(start, store_record=store_record, by="system", fetch=fetch_identity or fetch_pubchem)
    accepted_paths = [p for p in ("drug.pubchem_cid", "drug.smiles", "drug.inchikey", "drug.mw_free_base", "drug.mw_salt")
                      if brief.get(p) != start.get(p)]
    result: dict[str, Any] = {"identity_notes": notes, "run_id": None, "status": "IDENTITY_ONLY"}
    drafted: list[str] = []
    a1: tuple[Any, Any, int] | None = None              # A1's run, its outcome and its turns

    def code_reads(produced: ProjectBrief) -> ProjectBrief:
        # what A1 left empty, read by code before A1 drafts the ICH M15 ratings, so that draft has a question and a
        # context of use to start from (the owner, 2026-11-07: the risk was left empty)
        produced, paths = read_for_start(library, produced)
        drafted.extend(paths)
        return produced

    if model is not None:
        run = agent_jobs.AgentRun(getattr(store, "root", None), tenant_id=tenant_id, project_id=project_id,
                                  agent="A1-proposal-intake", model=model, max_turns=max_turns)
        turns = 0

        def log_step(step: dict[str, Any]) -> None:
            nonlocal turns
            if step.get("type") == "model_turn":       # the turns Agent activity counts in the run's steps (`_run_row`)
                turns += 1
            run.log_step(step)

        outcome = agent_jobs.proposal_intake(model, library=library, brief=brief, actor=run.actor,
                                             context_note=context_note, max_turns=max_turns, log_step=log_step,
                                             before_risk=code_reads)
        # the failure's kind beside its words (P21): Start says what to fix from the kind, not from the wording
        run.finish(outcome, {"accepted": len(outcome.accepted), "rejected": len(outcome.rejected),
                             "summary": outcome.summary[:4000], "error": outcome.error, "failure": outcome.failure})
        brief = outcome.brief
        accepted_paths += [a["path"] for a in outcome.accepted]
        result.update(run_id=run.run_id, status=outcome.status, accepted=len(outcome.accepted),
                      rejected=len(outcome.rejected))
        a1 = (run, outcome, turns)
    # what the agent left empty (or everything, with agents off), drafted by code from the proposal's words, each to
    # confirm on Start (the owner, 2026-11-06: everything there, pre-selected); then the ICH M15 ratings by the rule
    # `m15_draft.yaml` when nothing suggested them (approved by the owner 2026-11-07; UNVERIFIED)
    brief = code_reads(brief)
    brief, ruled = draft_risk(brief, proposal=[s.text for s in sentences(library)])
    drafted += ruled
    accepted_paths += drafted
    result["drafted_by_code"] = len(dict.fromkeys(drafted))
    with ws.editing(ArtifactKind.BRIEF, BRIEF_ID):  # the person may have edited the brief while A1 read
        merged = _merge_agent_result(_brief(ws) or start, brief, accepted_paths)
        actor, reason = _a1_version(merged, *a1) if a1 else ("system", "drug identity resolved")
        reason += f"; {result['drafted_by_code']} drafted by code" if drafted else ""
        version = save_brief(ws, merged, actor=actor, reason=reason, derived_from=_document_refs(ws))
        refresh_data_plan(ws, actor=actor, reason="derived from the brief")
    result["brief_version"] = version.version
    return result


def _start_extraction(store: ProjectStore, principal: Principal, project_id: str, context_note: str) -> dict[str, Any]:
    # the proposal goes only where the project's files may go (the governance review, 2026-11-22)
    model, problem = agent_jobs.project_model("A1", Workspace(store, principal.tenant_id, project_id))
    if model is None and problem is None:
        problem = "agents are off: identity resolved; fill the rest of the brief by hand"

    def job() -> None:
        run_extraction(store, principal.tenant_id, project_id, by=principal.user_id, context_note=context_note,
                       model=model)

    jobs.start(store, principal.tenant_id, project_id, "extraction", job, by=principal.user_id,
               busy="an extraction is already running for this project", name=f"extract-{project_id}")
    return {"started": True, "agents": model is not None, "problem": problem}


# --- P0 ------------------------------------------------------------------------------------------------------


@router.post("/projects:initiate", status_code=201, **answers(ProjectStarted))
async def initiate_project(
    principal: Writer, store: StoreDep, projects: ProjectsDep, settings: SettingsDep,
    drug_name: Annotated[str, Form(min_length=1)],
    files: Annotated[list[UploadFile], File()] = [],  # noqa: B006 - FastAPI's form-file default
    client_files: Annotated[list[UploadFile], File()] = [],  # noqa: B006
    name: Annotated[str, Form()] = "",
    context: Annotated[str, Form()] = "",
    extract: Annotated[bool, Form()] = True,
    tags: Annotated[str, Form()] = "",
    dataroom: Annotated[bool, Form()] = False,
) -> dict[str, Any]:
    """P0: create the project from the drug name, the technical proposal and the client's files (one upload, map rows
    p0-files and p3-upload), then start the extraction.

    `dataroom` (plan 2026-11-27 step 1, the owner's D1 and D2; the "Start from proposal" page sends it): the client's
    files go to the project's Data room as its uploads, untagged (A7 sorts them), and its run starts at once, whatever it
    may cost (the owner, 2026-11-28: no estimate shown; the paid models' run and month caps still pause it). Without
    it (the earlier reader, until step 3 retires it): each client file is read into Inputs, a file that cannot be read
    is answered with the reason and the project still starts; `tags` says what each file is, per file name (plan
    2026-11-03 §3.1), and each answer says the tag kept and any other tag code read from the file's content."""
    given_tags = tags_form(tags)
    read, write = projects
    title = name.strip() or f"{drug_name.strip()} PBPK"
    project_id = base = _slug(title)
    while read.get_project(principal.tenant_id, project_id) is not None:   # a taken id would take that project over
        project_id = f"{base}-{uuid.uuid4().hex[:4]}"
    payloads = [(f.filename or "upload", await f.read()) for f in files]
    client_payloads = [(f.filename or "client-file", await f.read()) for f in client_files]
    if not payloads and not context.strip():
        raise HTTPException(status_code=422, detail="upload the technical proposal (or at least describe the project)")
    ws = Workspace(store, principal.tenant_id, project_id)
    library = DocumentLibrary(ws)
    documents = []
    try:
        for filename, data in _proposal_files(payloads):
            documents.append(library.add(data, filename, role="proposal", by=principal.user_id))
        if context.strip():
            documents.append(library.add_text(context.strip(), "project-context.md", role="context", by=principal.user_id,
                                              note="typed at project start"))
    except DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    write.put_project(principal.tenant_id, ProjectRecord(id=project_id, name=title, compounds=[drug_name.strip()],
                                                         openQuestions=0, risk="medium", questions=[], pipeline=True).stored())
    record_creator(settings, principal, project_id)
    brief = empty_brief(drug_name, by=principal.user_id)
    version = save_brief(ws, brief, actor=principal.user_id, reason="project started",
                         derived_from=[d.ref for d in documents])
    refresh_data_plan(ws, actor=principal.user_id, reason="derived from the brief")
    room = DataRoomStore(ws) if dataroom and client_payloads else None
    if room is not None and not room.available:
        room = None              # a store with no file folder keeps no Data room: the earlier reader takes the files
    read_files: list[dict[str, Any]] = []
    if room is None and client_payloads:
        # one delivery for the client's files of this request (the intake pipeline, in `both`); a ZIP is one answer per
        # member
        delivery = intake_pipeline_jobs.open_delivery(ws, by=principal.user_id)
        read_files = [answer for filename, data in client_payloads
                      for answer in _read_client_file(ws, library, brief, filename, data, by=principal.user_id,
                                                      tag=given_tags.get(filename), delivery=delivery)]
    extraction = _start_extraction(store, principal, project_id, context.strip()) if extract else None
    if extract:   # the compound's values from the start, while the person and A1 work on Start (plan 2026-11-05 §3.3)
        start_compound_job(store, principal.tenant_id, project_id, by=principal.user_id)
    if read_files:
        # what code could not do with the client's files, by the agent on arrival (§3.1): queued whatever else starts, so
        # no file given at the start is missed (plan 2026-11-10, R1)
        read_later(store, principal.tenant_id, project_id, [r["id"] for r in read_files if r.get("id")],
                   by=principal.user_id)
    in_room = _to_dataroom(store, room, client_payloads, by=principal.user_id) if room is not None else None
    return envelope({"project_id": project_id, "name": title, "documents": [_document_view(d) for d in documents],
                     "client_files": read_files, "brief_version": version.version, "extraction": extraction,
                     "dataroom": in_room})


def _proposal_files(payloads: list[tuple[str, bytes]]) -> list[tuple[str, bytes]]:
    """The proposal files of an upload: a file as it came, a ZIP marked as the proposal (T18b-4, v2 S13) as its members,
    each one a proposal document read as a single proposal file is. A member the document reader does not take (a binary
    file, a picture inside) is left out; a ZIP with no readable member is refused with its name."""
    out: list[tuple[str, bytes]] = []
    for filename, data in payloads:
        if not is_zip_name(filename):
            out.append((filename, data))
            continue
        try:
            members = zip_members(data, filename)
        except ValueError as exc:
            raise DocumentError(str(exc)) from exc
        readable = []
        for name, member in members:
            try:
                extract_document(member, name)
            except DocumentError:
                continue
            readable.append((name, member))
        if not readable:
            raise DocumentError(f"{filename}: no file in the ZIP can be read as a proposal (PDF, Word, Markdown, text, CSV or "
                                "Excel); mark it as the client's files instead")
        out += readable
    return out


def _to_dataroom(store: ProjectStore, room: DataRoomStore, payloads: list[tuple[str, bytes]], *,
                 by: str) -> dict[str, Any]:
    """A new project's client files into its Data room, as they came (a ZIP is unpacked when they are read), and its run
    started at once (plan 2026-11-27 step 1; D1, D2), whatever it may cost: the owner, 2026-11-28, "no need to show this
    to the user, irrespective of cost ... continue to start the run". No estimate is made or asked for; the paid
    models' hard caps (`platform_settings.PaidCaps`: per run and per month) still pause a run that reaches one."""
    empty = [name for name, data in payloads if not data]
    for name, data in payloads:
        if data:
            room.add_upload(name, data, by=by)
    problem = f"{', '.join(empty)}: empty, not added" if empty else ""
    answer: dict[str, Any] = {"uploads": len(room.uploads()), "run": "not_started", "problem": problem}
    if not room.uploads():
        return answer
    try:
        dataroom_runs.begin(store, room, by=by)
    except HTTPException as exc:
        return answer | {"problem": "; ".join(p for p in (problem, str(exc.detail)) if p)}
    return answer | {"run": "started"}


def _read_client_file(ws: Workspace, library: DocumentLibrary, brief: ProjectBrief, filename: str, data: bytes, *,
                      by: str, tag: tuple[TagKind, str] | None = None, delivery: str = "") -> list[dict[str, Any]]:
    """One client file given at project start, read into Inputs like an upload there (`client_data.ingest`, through the
    intake pipeline's hook): one answer, or with the pipeline on one per member of a ZIP (each refused member with its
    reason)."""
    version = ws.latest(ArtifactKind.REQUIREMENTS, "main")
    matrix = RequirementMatrix.from_content(version.content) if version else None
    problems: list[tuple[str, str]] = []
    try:
        answers = intake_pipeline_jobs.receive(ws, library, data, filename, by=by, delivery=delivery, ingest=ingest,
                                               matrix=matrix, brief=brief, tag=tag)
    except intake_pipeline_jobs.MemberRefusals as exc:
        answers, problems = exc.accepted, exc.problems
    except (DocumentError, ValueError) as exc:
        return [{"file": filename, "id": None, "template": False, "problem": str(exc)}]
    return [*({"file": read["file"], "id": read["id"], "template": read["template"], "problem": None,
               "sha256": read["sha256"], **file_tag_view(library, read["sha256"])} for read in answers),
            *({"file": path, "id": None, "template": False, "problem": reason} for path, reason in problems)]



# --- documents -----------------------------------------------------------------------------------------------


@router.post("/projects/{project_id}/documents", status_code=201, **answers(DocumentsAdded))
async def upload_documents(project_id: str, principal: Writer, store: StoreDep,
                           files: Annotated[list[UploadFile], File()],
                           role: Annotated[str, Form()] = "proposal",
                           step: Annotated[str, Form()] = "", task: Annotated[str, Form()] = "",
                           read: Annotated[bool, Form()] = False) -> dict[str, Any]:
    """Store documents in the project's library. `step` and `task`: what they relate to (the "Add data" card). `read`:
    also read each one for data (plan 2026-11-10, R2; "Add data" asks for it by default): a PDF, Word file or workbook
    added as an annex, context, paper or other document is read by code and queued for the reading agent, its role
    kept; `reading` names the files queued, `not_read` the ones that are not, with why."""
    if role not in ("proposal", "annex", "context", "client_file", "paper", "other"):
        raise HTTPException(status_code=422, detail=f"unknown document role {role!r}")
    relates_to = relates_to_form(step, task)
    ws = workspace_for(project_id, principal, store)
    library = DocumentLibrary(ws)
    added, payloads = [], []
    refused: DocumentError | None = None
    for f in files:
        data, name = await f.read(), f.filename or "upload"
        try:
            added.append(library.add(data, name, role=role, by=principal.user_id, relates_to=relates_to))  # type: ignore[arg-type]
        except DocumentError as exc:
            refused = exc
            break
        payloads.append((name, data))
    reading: list[str] = []
    not_read: list[str] = []
    if read and role in READ_ROLES and payloads:
        # the files stored before a refused one are read too (plan 2026-11-10, R1: no file is dropped)
        sids, reading, not_read = ingest_for_reading(ws, library, payloads, by=principal.user_id, relates_to=relates_to)
        read_later(store, principal.tenant_id, project_id, sids, by=principal.user_id)
    if refused is not None:
        raise HTTPException(status_code=422, detail=str(refused)) from refused
    entries = library.entries()
    hidden = blinded_sources(ws) if added else None
    return envelope({"documents": [_document_view(d, withdrawn=_withdrawn(entries, d), hidden=hidden) for d in added],
                     "reading": reading, "not_read": not_read})


def _withdrawn(entries: dict[str, LibraryEntry], version) -> bool:
    entry = entries.get(document_record(version).sha256)
    return bool(entry and entry.withdrawn)


@router.get("/projects/{project_id}/documents", **answers(Documents))
def list_documents(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    library = DocumentLibrary(ws)
    entries = library.entries()
    hidden = blinded_sources(ws)                # D-15: the digitizer and the original are not offered for these
    return envelope({"documents": [_document_view(d, withdrawn=_withdrawn(entries, d), hidden=hidden)
                                   for d in library.documents()]})


@router.get("/projects/{project_id}/library", **answers(LibraryPage))
def get_library(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """The project's document library (plan 2026-10-28, PR 1): every document with who added it and what cites it."""
    ws = workspace_for(project_id, principal, store)
    return envelope({"documents": [row.model_dump() for row in library_rows(ws)]})


class LibraryReason(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


def _entry_view(sha256: str, entry: LibraryEntry) -> dict[str, Any]:
    return {"sha256": sha256, **entry.model_dump(mode="json")}


@router.post("/projects/{project_id}/documents/{sha256}:withdraw", **answers(LibraryEntryView))
def withdraw_document(project_id: str, sha256: str, body: LibraryReason, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Withdraw a document with a reason (the owner's answer 12): never erased, marked in the library, hidden from the
    agents. The values already taken from it keep their citation; a person rejects them on Inputs if they must go."""
    library = DocumentLibrary(workspace_for(project_id, principal, store))
    try:
        return envelope(_entry_view(sha256, library.withdraw(sha256, by=principal.user_id, reason=body.reason)))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="no such document") from exc
    except LibraryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class TagBody(BaseModel):
    kind: TagKind
    study: str = Field(default="", max_length=80)


@router.post("/projects/{project_id}/documents/{sha256}:tag", **answers(LibraryEntryView))
def tag_document(project_id: str, sha256: str, body: TagBody, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Set or change a client file's tag (plan 2026-11-03 §3.1, option D: editable at any time). It settles an open
    proposal: used when the person took the proposed kind, kept otherwise. No reason is asked."""
    library = DocumentLibrary(workspace_for(project_id, principal, store))
    try:
        return envelope(_entry_view(sha256, library.tag(sha256, body.kind, by=principal.user_id, study=body.study)))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="no such document") from exc
    except LibraryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/projects/{project_id}/documents/{sha256}:restore", **answers(LibraryEntryView))
def restore_document(project_id: str, sha256: str, body: LibraryReason, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Put a withdrawn document back in use, with a reason."""
    library = DocumentLibrary(workspace_for(project_id, principal, store))
    try:
        return envelope(_entry_view(sha256, library.restore(sha256, by=principal.user_id, reason=body.reason)))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="no such document") from exc
    except LibraryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/projects/{project_id}/documents/{sha256}/pages/{page}", **answers(DocumentPage))
def document_page(project_id: str, sha256: str, page: int, principal: Reader, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    library = DocumentLibrary(ws)
    version = library.by_sha(sha256)
    text = library.page_text(sha256, page)
    if version is None or text is None:
        raise HTTPException(status_code=404, detail="no such document page")
    record = document_record(version)
    # a file that holds a blinded study's values (`blinded_sources`: the delivery's and the project's list): every digit
    # of its pages is masked, as the delivery's source view masks a text of such a file (D-15; final review INT-3)
    hidden = blinded_sources(ws)
    blinded = hidden.file(sha256)
    return envelope({"sha256": sha256, "name": record.name, "page": page, "n_pages": record.n_pages,
                     "text": intake_decisions.mask(text) if blinded else text, "blinded": blinded,
                     "blinded_by": hidden.studies(sha256)})


@router.get("/projects/{project_id}/documents/{sha256}/figures", **answers(DocumentFigures))
def document_figures(project_id: str, sha256: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """The images placed in a PDF, page by page, where each sits (the digitizer crops the page to one); [] for a file
    that is not a PDF."""
    from modeler_intake.documents import pdf_figures

    ws = workspace_for(project_id, principal, store)
    version = DocumentLibrary(ws).by_sha(sha256)
    path = store.blob_path(principal.tenant_id, project_id, sha256) if version else None
    if version is None or path is None:
        raise HTTPException(status_code=404, detail="no such document")
    if document_record(version).kind != "pdf":
        return envelope({"sha256": sha256, "figures": []})
    try:
        figures = pdf_figures(path.read_bytes())
    except DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return envelope({"sha256": sha256, "figures": [{"page": f.page, "name": f.name, "box": list(f.box), "width": f.width,
                                                     "height": f.height} for f in figures]})


@router.get("/projects/{project_id}/documents/{sha256}/raw")
def document_raw(project_id: str, sha256: str, principal: Reader, store: StoreDep) -> FileResponse:
    """The stored file itself. A file that holds a blinded study's values (`blinded_sources`, D-15) is not served until
    the MAP is signed: 409 BLINDED (final review INT-3). Its pages are read masked (`pages/{n}`); a blinded dataset is
    seen for a check through `datasets/{id}:reveal`, with a reason on the audit chain, which gives its values, never the
    file."""
    ws = workspace_for(project_id, principal, store)
    version = DocumentLibrary(ws).by_sha(sha256)
    path = store.blob_path(principal.tenant_id, project_id, sha256) if version else None
    if path is None:
        raise HTTPException(status_code=404, detail="no such document")
    if blinded_sources(ws).file(sha256):
        raise HTTPException(status_code=409, detail={"code": "BLINDED", "message": (
            "this file holds the values of a study blinded until the MAP is signed (D-15): its original is not served "
            "until then; its pages are shown with their numbers masked")})
    record = document_record(version)
    return FileResponse(path, media_type=record.media_type, filename=record.name)


# --- the brief -----------------------------------------------------------------------------------------------


def _tier_criteria() -> dict[str, Any]:
    """What each tier asks of the verdicts (the acceptance ruleset, UNVERIFIED), and the loosest internal target it
    admits (MS-01 §8), shown beside the model risk."""
    ruleset = load_acceptance_ruleset()
    criteria = {}
    for tier, rules in ruleset["tiers"].items():
        folds = {name: rule["max_fold"] for name, rule in rules["pk_parameters"].items() if "max_fold" in rule}
        within = " and ".join(f"{name} within {fold:g}-fold" for name, fold in folds.items())
        criteria[tier] = f"{within}, in {rules['min_fraction_within']:.0%} of studies"
        if pe := rules.get("prediction_error"):   # FS-28: on top of the fold limit, for every comparison
            bound = "<" if pe.get("strict", True) else "≤"
            criteria[tier] += (f"; and |prediction error| {bound} {pe['max_abs_pct']:g} % for "
                               f"{' and '.join(pe['parameters'])} of every study")
    return {"criteria": criteria, "target_max": {tier: round(loosest_internal_target(tier, ruleset), 1) for tier in criteria},
            "ruleset": f"{ruleset['id']}@{ruleset['version']} ({ruleset['status']})"}


def _applications_view() -> list[dict[str, Any]]:
    """Each application with its plain name and the data it adds to what the model needs (the requirement templates)."""
    adds = application_additions()
    return [{"option": option, "code": option.split(" ", 1)[0], "name": option.split(" ", 1)[1],
             "adds": adds.get(option.split(" ", 1)[0], [])} for option in APPLICATIONS]


def _brief_view(ws: Workspace) -> dict[str, Any]:
    """The brief page as the reader may see it: no quote from a file D-15 withholds now (T92, D8), at any depth."""
    return without_withheld_cites(_brief_page(ws), withheld_files(ws))


def _brief_page(ws: Workspace) -> dict[str, Any]:
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    if version is None:
        raise HTTPException(status_code=404, detail="this project has no brief yet (start it from a technical proposal)")
    brief = ProjectBrief.from_content(version.content)
    issues = validate_brief(brief)
    runs = agent_jobs.project_runs(getattr(ws.store, "root", None), ws.tenant_id, ws.project_id)
    risk = risk_check(brief)
    plan = ws.latest(ArtifactKind.REQUIREMENTS, "main")
    return {
        "artifact": version_view(ws, version, with_content=False), "brief": brief.to_content(),
        "issues": [{"code": i.code, "path": i.path, "message": i.message} for i in issues],
        "blocking": len(issues), "summary": summary(brief), "catalog": catalog(),
        "agents": agent_jobs.agents_status("A1", ws=ws), "extraction_running": jobs.running(ws.store, ws.tenant_id, ws.project_id, "extraction"),
        "runs": [{k: r.get(k) for k in ("run_id", "agent", "status", "provider", "model", "started_at", "finished_at",
                                         "summary")} for r in runs[:5]],
        "start": {"problems": start_problems(brief), "issues": [i.model_dump() for i in start_issues(brief)],
                  "gates": [g.model_dump() for g in scope_gates(brief)],
                  "risk": {"allowed": list(risk.allowed) if risk.allowed else None, "problems": list(risk.problems),
                           "admitted": admitted_tiers(), **_tier_criteria(), "target_default": DEFAULT_INTERNAL_TARGET_PE,
                           "disagreements": [asdict(d) for d in rating_disagreements(brief)]},
                  "applications": _applications_view(),
                  "pathway_suggestions": pathway_suggestions(),
                  # the published OSP model's enzymes and transporters the proposal does not name (page review 1)
                  "pathways_not_named": pathways_not_named(brief, [i.target for i in evidence_items(ws)
                                                                   if i.source_type is SourceType.OSP_LIBRARY]),
                  # what only the client can send (page review 1, decision 2b): the data plan's client items
                  "client_request": [line.model_dump() for line in client_request(RequirementMatrix.from_content(plan.content))]
                  if plan else [],
                  "room": _room_view(brief, room_basis(ws, full=False))},
    }


def _room_view(brief: ProjectBrief, room: RoomBasis | None) -> dict[str, Any] | None:
    """The Data room's card as Start shows it, and where Start's own word differs (advice, never a block)."""
    if room is None:
        return None
    return {"confirmed_card": room.confirmed, "question": room.card.question,
            "applications": [application_label(c) for c in room.codes], "applications_chosen": room.applications_chosen,
            "advice": [a.model_dump() for a in room_advice(brief, room)]}


@router.get("/projects/{project_id}/brief", **answers(BriefPage))
def get_brief(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    return envelope(_brief_view(workspace_for(project_id, principal, store)))


class ExtractRequest(BaseModel):
    context_note: str = ""


@router.post("/projects/{project_id}/brief:from-dataroom", **answers(RoomFilled))
def fill_brief_from_dataroom(project_id: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Start from the Data room (plan 2026-11-24 §7, phase 4, B4): the question, context of use, applications, agencies,
    products and roles, scenarios, formulation types and populations the room's confirmed question card and studies
    state, drafted into the brief (DRAFTED, each with the quotes it rests on, to confirm on Start), then the ICH M15
    ratings by the rule. A person's value, or a document's, is never overwritten: Start advises where they differ. 409
    while the room has no confirmed question card."""
    ws = workspace_for(project_id, principal, store)
    try:
        # the answer quotes no file D-15 withholds now (T92, D8); the brief keeps the room's citations as drafted, and
        # every route that answers the brief leaves out those of a withheld file (`audit_masks`)
        return envelope(without_withheld_cites(draft_brief_from_room(ws, by=principal.user_id), withheld_files(ws)))
    except RoomError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/projects/{project_id}/brief:extract", status_code=202, **answers(ExtractionStart))
def extract_brief(project_id: str, body: ExtractRequest, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    if ws.latest(ArtifactKind.BRIEF, BRIEF_ID) is None:
        raise HTTPException(status_code=404, detail="no brief to extract into")
    return envelope(_start_extraction(store, principal, project_id, body.context_note))


class FieldChange(BaseModel):
    path: str = Field(min_length=1)
    status: Literal["EDITED", "CONFIRMED", "NOT_APPLICABLE", "MISSING"]
    value: Any = None
    unit: str | None = None
    note: str = ""


class BriefEdit(BaseModel):
    changes: list[FieldChange] = Field(min_length=1)
    reason: str = ""     # optional (D-27): the version records the fields changed when none is given
    preview: bool = False


def _apply_changes(brief: ProjectBrief, changes: list[FieldChange], by: str) -> ProjectBrief:
    for change in changes:
        try:
            brief = edit_field(brief, change.path, value=change.value, unit=change.unit, status=FieldStatus(change.status),
                               note=change.note or "", by=by)
        except (EditError, BriefPathError) as exc:
            raise HTTPException(status_code=422, detail=f"{change.path}: {exc}") from exc
    return brief


@router.put("/projects/{project_id}/brief", **answers(BriefPage | BriefImpact))
def edit_brief(project_id: str, body: BriefEdit, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Change fields (no reason asked, D-27). A model risk outside what its ICH M15 ratings admit is refused. With
    ``preview`` the impact is returned and nothing is saved; otherwise the data plan follows the new brief."""
    ws = workspace_for(project_id, principal, store)
    with ws.editing(ArtifactKind.BRIEF, BRIEF_ID):
        current = _brief(ws)
        if current is None:
            raise HTTPException(status_code=404, detail="no brief")
        updated = _apply_changes(current, body.changes, principal.user_id)
        refused = risk_check(updated).refused
        if refused:
            raise HTTPException(status_code=422, detail=f"acceptance.tier: {refused}")
        if body.preview:
            # what the edit would change, with no quote of a file D-15 withholds now (T92, D8)
            content = updated.to_content()
            impact = impact_view(ws.impact(ArtifactKind.BRIEF, BRIEF_ID, content))
            impact["changes"] = brief_changes(impact["changes"], [current.to_content(), content], withheld_files(ws))
            return envelope({"impact": impact})
        reason = body.reason.strip() or "edited: " + ", ".join(dict.fromkeys(c.path for c in body.changes))
        save_brief(ws, updated, actor=principal.user_id, reason=reason)
        refresh_data_plan(ws, actor=principal.user_id, reason="derived from the brief")
        return envelope(_brief_view(ws))


class ItemRemoval(BaseModel):
    group: str
    index: int = Field(ge=0)
    reason: str = Field(min_length=1)


@router.post("/projects/{project_id}/brief/items:remove", **answers(BriefPage))
def remove_brief_item(project_id: str, body: ItemRemoval, principal: Writer, store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    with ws.editing(ArtifactKind.BRIEF, BRIEF_ID):
        current = _brief(ws)
        try:
            updated = remove_item(current, body.group, body.index)
        except BriefPathError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        save_brief(ws, updated, actor=principal.user_id, reason=body.reason)
        refresh_data_plan(ws, actor=principal.user_id, reason="derived from the brief")
        return envelope(_brief_view(ws))


class QuestionAnswer(BaseModel):
    answer: str = ""
    status: Literal["answered", "accepted_as_limitation", "open"] = "answered"


@router.post("/projects/{project_id}/brief/questions/{question_id}", **answers(BriefPage))
def answer_question(project_id: str, question_id: str, body: QuestionAnswer, principal: Writer,
                    store: StoreDep) -> dict[str, Any]:
    ws = workspace_for(project_id, principal, store)
    with ws.editing(ArtifactKind.BRIEF, BRIEF_ID):
        current = _brief(ws)
        if current is None or not any(q.id == question_id for q in current.questions):
            raise HTTPException(status_code=404, detail="no such question")
        if body.status != "open" and not body.answer.strip():
            raise HTTPException(status_code=422, detail="give the answer, or the reason it is accepted as a limitation")
        questions = tuple(q.model_copy(update={"answer": body.answer.strip(), "status": body.status})
                          if q.id == question_id else q for q in current.questions)
        updated = current.model_copy(update={"questions": questions})
        save_brief(ws, updated, actor=principal.user_id, reason=f"question {question_id} {body.status.replace('_', ' ')}")
        refresh_data_plan(ws, actor=principal.user_id, reason="derived from the brief")
        return envelope(_brief_view(ws))


# --- agent runs ----------------------------------------------------------------------------------------------


def _run_row(root: str, record: dict[str, Any]) -> dict[str, Any]:
    """A run as Agent activity lists it: its record's keys, and what its steps say (turns, refusals, a fallback)."""
    steps = agent_jobs.run_steps(root, record["run_id"])
    kinds = [s.get("kind") for s in steps]
    switch = next((s.get("content") or {} for s in steps if s.get("kind") == "model_switch"), None)
    named = re.match(r"A\d+", record["agent"])          # "A4-sheet-reading" is A4 (platform_settings.AGENTS)
    return {"run_id": record["run_id"], "agent": record["agent"],
            "agent_label": AGENTS.get(named.group(0)) if named else None, "provider": record.get("provider"),
            "model": record["model"], "started_by": record.get("started_by"), "started_at": record["started_at"],
            "finished_at": record.get("finished_at"), "status": record["status"], "turns": kinds.count("model_turn"),
            "input_tokens": int(record.get("input_tokens") or 0), "output_tokens": int(record.get("output_tokens") or 0),
            "refusals": kinds.count("tool_call_rejected"), "fallback_from": (switch or {}).get("from")}


@router.get("/projects/{project_id}/agent-runs", **answers(AgentRunList))
def list_agent_runs(project_id: str, principal: Reader, store: StoreDep,
                    limit: Annotated[int, Query(ge=1, le=200)] = 50, before: str | None = None) -> dict[str, Any]:
    """The project's agent runs, newest first, `limit` at a time; `before` (a run's id, the last page's `next_before`)
    gives the older ones after it (R-N05). Only this company's runs of this project."""
    ws = workspace_for(project_id, principal, store)
    root = getattr(store, "root", "")
    runs = sorted(agent_jobs.project_runs(root, ws.tenant_id, project_id),
                  key=lambda r: (r["started_at"], r["run_id"]), reverse=True)
    start = 0
    if before is not None:
        at = next((i for i, r in enumerate(runs) if r["run_id"] == before), None)
        if at is None:
            raise HTTPException(status_code=404, detail="no such agent run on this project")
        start = at + 1
    page = runs[start:start + limit]
    more = start + limit < len(runs)
    return envelope({"runs": [_run_row(root, r) for r in page], "next_before": page[-1]["run_id"] if page and more else None})


@router.get("/projects/{project_id}/agent-runs/{run_id}", **answers(AgentRunDetail))
def get_agent_run(project_id: str, run_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    require_project(project_id, principal)
    root = getattr(store, "root", "")
    try:
        record = agent_jobs.run_record(root, run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="no such agent run") from exc
    if record.get("project_id") != project_id or record.get("tenant_id") != principal.tenant_id:
        raise HTTPException(status_code=404, detail="no such agent run")
    return envelope({"run": record, "steps": agent_jobs.run_steps(root, run_id)})

