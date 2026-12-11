"""The Data room's API (plan 2026-11-21 v2 §5, §9 "API"), under `/projects/{project_id}/dataroom`.

- `uploads`: the client's delivery, many files or a zip, stored as they came (`DataRoomStore.add_upload`); `import-existing`:
  an existing project's recorded client files added as uploads, each once (`reading.import_existing`).
- `run`: the background run (`agent_jobs.dataroom_run`, the one seam to the agents, rule B4): the files read by code,
  OCR included, then A6-A10 where each has a model; one run at a time per project (409 while one runs). Its record,
  with each stage's live counts, is `GET run`. A run that stops for a reason that passes (a provider down or
  rate-limited, a paid model's cap, a chosen model that cannot be used) is paused, not failed: it resumes by itself,
  when the administrator changes what stopped it, or now (`run:resume`), where it stopped (`dataroom_runs`). `GET
  run/estimate`: what the next run is expected to cost on paid models, asked once before a paid run starts.
- `""`: the whole room (`modeler_project.dataroom.room_view`), as the page and the report show it. It is assembled
  from the store's files, so it is kept per project and assembled again only when one of them changed.
- the modeler's word: the question card, a decision, a value entered with its reason, a data request's wording or
  status, a click on a brief item a decision leaves open (`settle`), a subject left out of a study's analysis by hand
  (`studies/{study}/exclusions`, T68). Each is audited by the store, as the signed-in person; each answers the room as
  it now is.
- "Send to the model": what would be sent now and what blocks it (`publication`, nothing written), and the sending
  itself (`publish`), signed with the token's recent step-up (never a password), 409 with every reason while anything
  blocks it (`modeler_project.dataroom.publish`).
- `readings` (plan 2026-12-11 §T80): the frozen reading the project uses for each file, and what it could take instead.
  A newer reading never replaces one by itself: `readings/{sha256}:reread` reads a file again (a run; nothing used
  changes), `readings/{sha256}/diff` says what another reading would change, and `readings/{sha256}:accept` takes it,
  with a reason. A reading with only the items the checklists gained (a run makes it) is taken at the next send, whose
  plan says what it adds. `readings/{sha256}/corrections` (§T81): a person's correction of the reading the project uses
  ("the file says 22, not 24"), a new reading, never an edit in place, signed with the token's recent step-up as the
  send is.
- the source viewer: a delivered file's pages drawn as they were read (the reading copy made again from its bytes,
  `modeler_intake.room.reading_pdf`), each page's size in points so a chip's box is highlighted where it falls, and a
  sheet's or a body's numbered lines.

Reading is for the project's members; every change is for the roles that edit Inputs, and only the project's owner
(`ownership.owner_guard`, applied in `main.py`). No path is built from input that is not a checked sha256.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
from collections import Counter
from collections.abc import Callable
from typing import Annotated, Any, Literal, get_args

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from modeler_api import agent_jobs, dataroom_runs, jobs
from modeler_api.auth import Principal, ensure_step_up
from modeler_api.compliance.signatures import SignatureMeaning, Signer, sign_after_step_up
from modeler_api.config import Settings, SettingsDep
from modeler_api.deps import Reader, StoreDep, Writer, blinded_sources, workspace_for
from modeler_api.part11 import record_signature
from modeler_api.responses import Envelope, answers, envelope
from modeler_api.room_cache import _Memo, room_of
from modeler_api.views.dataroom import (
    PublicationSent,
    RoomPublication,
    RoomPublished,
    RoomReadingCorrected,
    RoomReadingDiff,
    RoomReadings,
    RoomRun,
    RoomRunEstimate,
    RoomUploaded,
    RoomUploads,
    SourceFile,
    SourcePart,
)
from modeler_intake.room import Part, document_parts, page_png, reading_pdf
from modeler_intake.room_specs import QuestionCard
from modeler_project import ProjectStore, Workspace
from modeler_project.brief import ProjectBrief
from modeler_project.brief_ops import BRIEF_ID
from modeler_project.dataroom import DataRoomStore, DataRoomView, room_view
from modeler_project.dataroom.clinical import subject_id
from modeler_project.dataroom.file_readings import (
    FactCorrection,
    FileReading,
    ItemState,
    ReadingStore,
    corrected,
    correction_record,
    correction_sha256,
    reading_diff,
    same_lines,
    to_extraction,
)
from modeler_project.dataroom.model import EXCLUDED_BY_HAND, FileView, Value
from modeler_project.dataroom.publish import (
    Publication,
    basis_sha256,
    plan_publication,
    publication_basis,
    publication_id,
    publication_record,
    publish,
    sent_readings,
)
from modeler_project.dataroom.reading import import_existing
from modeler_project.dataroom.reading_changes import (
    Addition,
    addition_notes,
    correct_reading,
    take_reading,
    waiting_additions,
)
from modeler_project.dataroom.withheld import LINE as WITHHELD_LINE
from modeler_project.dataroom.withheld import RoomWithheld, withheld_file, withheld_of, withhold_room
from modeler_project.inputs import refresh_inputs
from modeler_project.intake_decisions import mask
from modeler_project.members import Memberships
from modeler_project.room_decisions import SettleRefused, need_items, pending, project_decision, projected, settle
from modeler_project.workspace import ArtifactKind

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["dataroom"])

BASE = "/projects/{project_id}/dataroom"
BUSY = dataroom_runs.BUSY
STOPPED = "the run stopped before it finished (the server restarted): run it again"
# the room's answer carries every field, set or not (the engine's models mark each one required in the contract)
ROOM = {"response_model": Envelope[DataRoomView]}
PNG = {"response_class": Response, "responses": {200: {"content": {"image/png": {}}, "description": "the page as a PNG"}}}


# --- the room, kept per project until one of its files changes (`room_cache`) ----------------------------------------


def _room(project_id: str, principal: Any, store: ProjectStore) -> DataRoomStore:
    room = DataRoomStore(workspace_for(project_id, principal, store))
    if not room.available:
        raise HTTPException(status_code=503, detail="the Data room keeps its files in the project store's folder, and this "
                                                    "server has none (MODELER_READ_ROOT)")
    return room


def _people(principal: Any, store: ProjectStore) -> dict[str, str]:
    """Each person's name by subject, as the people list names them, and the reader's own."""
    names = {principal.user_id: principal.printed_name}
    with contextlib.suppress(AttributeError, OSError, ValueError):   # a store with no file root keeps no people list
        names |= {p.subject: p.name for p in Memberships(store.root, principal.tenant_id,  # type: ignore[attr-defined]
                                                         store.audit(principal.tenant_id)).people()}
    return names


def _named(view: DataRoomView, principal: Any, store: ProjectStore) -> DataRoomView:
    """The room with each decision's maker named as the people list names them (the record keeps the subject)."""
    names = _people(principal, store)
    if not any(d.by in names for d in view.decisions) and not any(v.by in names for n in view.needs_you for v in n.values):
        return view
    needs = tuple(n.model_copy(update={"values": tuple(v.model_copy(update={"by": names.get(v.by, v.by)}) for v in n.values)})
                  if n.values else n for n in view.needs_you)
    return view.model_copy(update={"decisions": tuple(d.model_copy(update={"by": names.get(d.by, d.by)}) for d in view.decisions),
                                   "needs_you": needs})


def _with_brief_items(view: DataRoomView, ws: Workspace) -> DataRoomView:
    """The room with the brief items its decisions leave open (a decision not in the brief yet, a field where Start and the
    room differ) right after the question's item. A read: nothing is written, and the cached room stays without them."""
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    if version is None:
        return view
    brief = ProjectBrief.from_content(version.content)
    items = need_items(pending(brief, view), brief, view)
    if not items:
        return view
    needs = list(view.needs_you)
    at = next((i + 1 for i, n in enumerate(needs) if n.id == "question"), 0)
    return view.model_copy(update={"needs_you": tuple(needs[:at] + list(items) + needs[at:])})


def _answer(room: DataRoomStore, principal: Any) -> dict[str, Any]:
    """The room as the reader may see it: D-15 leaves out every value of a study blinded until the MAP is signed, and
    lists the files that hold them as blinded, with why (`dataroom.withheld`, by the one rule Inputs follows, T47)."""
    view = withhold_room(_with_brief_items(room_of(room), room.ws), blinded_sources(room.ws))
    return envelope(_named(view, principal, room.ws.store))


@router.get(BASE, **ROOM)
def get_dataroom(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """The whole Data room: files, the question, every section's values with their sources and statuses, the
    decisions, data requests, simulation plan and PK-Sim inputs."""
    return _answer(_room(project_id, principal, store), principal)


# --- uploads -------------------------------------------------------------------------------------------------------


@router.get(f"{BASE}/uploads", **answers(RoomUploads))
def get_dataroom_uploads(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    return envelope({"uploads": _room(project_id, principal, store).uploads()})


@router.post(f"{BASE}/uploads", status_code=201, **answers(RoomUploaded))
async def upload_dataroom_files(project_id: str, principal: Writer, store: StoreDep,
                 files: Annotated[list[UploadFile], File()]) -> dict[str, Any]:
    """Store the client's delivery as it came: many files, a zip, or both (an archive is unpacked when the files are
    read). A file sent twice is stored once."""
    room = _room(project_id, principal, store)
    added = []
    for one in files:
        data = await one.read()
        if not data:
            raise HTTPException(status_code=422, detail=f"{one.filename or 'a file'} is empty")
        added.append(room.add_upload(one.filename or "file", data, by=principal.user_id))
    return envelope({"added": added, "uploads": room.uploads()})


@router.post(f"{BASE}/import-existing", **answers(RoomUploaded))
def import_existing_files(project_id: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """An existing project's client files, as the earlier Inputs page recorded them, added as the Data room's uploads,
    each once (plan §4: "Open in the Data room" reads their stored files again). Run reads them."""
    room = _room(project_id, principal, store)
    added = import_existing(room, by=principal.user_id)
    return envelope({"added": added, "uploads": room.uploads()})


# --- the run -------------------------------------------------------------------------------------------------------


class RoomRunStart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stages: list[str] | None = Field(default=None, description="the stages to run (none named: every stage)")
    redo: list[str] = Field(default_factory=list, description="stages whose kept answers are made again")
    files: list[str] = Field(default_factory=list, description="the per-file stages for these files only (their paths)")


_PAUSE_KEYS = (("reason", "provider_unavailable"), ("said", ""), ("detail", ""), ("stage", ""), ("where", ""),
               ("per_file", False), ("done", 0), ("total", 0), ("at", ""), ("resume_at", None), ("kind", ""))


def _run_view(room: DataRoomStore, running: bool, raw: dict[str, Any] | None = None) -> dict[str, Any]:
    """The run's record as the page reads it; a run left "running" by a job that is gone (a restart) is failed."""
    raw = room.run() if raw is None else raw
    state = raw.get("state", "idle")
    stages = [{k: s.get(k, d) for k, d in (("id", ""), ("label", ""), ("agent", ""), ("state", "waiting"), ("done", 0),
                                            ("total", 0), ("note", ""))} for s in raw.get("stages", [])]
    error = str(raw.get("error") or "")
    if state == "running" and not running:
        state, error = "failed", STOPPED
        stages = [{**s, "state": "failed" if s["state"] == "running" else s["state"]} for s in stages]
    pause = raw.get("pause") if state == "paused" else None
    return {"state": state, "stages": stages, "agents": dict(raw.get("agents") or {}), "error": error,
            "started_at": raw.get("started_at"), "finished_at": raw.get("finished_at"),
            "pause": {k: pause.get(k, d) for k, d in _PAUSE_KEYS} if pause else None}


@router.get(f"{BASE}/run", **answers(RoomRun))
def get_dataroom_run(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    room = _room(project_id, principal, store)
    return envelope(_run_view(room, jobs.running(store, principal.tenant_id, project_id, "dataroom")))


@router.get(f"{BASE}/run/estimate", **answers(RoomRunEstimate))
def estimate_dataroom_run(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """What the next run is expected to cost on the paid models its agents start on, from the files still to read and
    their sizes (plan 2026-11-24 §2.4): the page asks once before a paid run starts. `paid` false: it costs nothing."""
    return envelope(agent_jobs.dataroom_estimate(_room(project_id, principal, store)))


@router.post(f"{BASE}/run:resume", status_code=202, **answers(RoomRun))
def resume_dataroom_run(project_id: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Resume a paused run now, where it stopped (plan 2026-11-24 §4): the stages and files it finished are not run
    again. 409 when the run is not paused, or one is running."""
    room = _room(project_id, principal, store)
    raw = room.run()
    if raw.get("state") != "paused":
        raise HTTPException(status_code=409, detail="the run is not paused: there is nothing to resume")
    if not dataroom_runs.resume(store, principal.tenant_id, project_id, by=principal.user_id, how="now"):
        raise HTTPException(status_code=409, detail=BUSY)
    # the page reads it as running at once; the job itself moves the record on, under the project's lease
    stages = [{**s, "state": "waiting" if s.get("state") == "paused" else s.get("state")} for s in raw.get("stages", [])]
    return envelope(_run_view(room, True, {**raw, "state": "running", "pause": None, "error": "", "stages": stages}))


@router.post(f"{BASE}/run", status_code=202, **answers(RoomRun))
def start_dataroom_run(project_id: str, principal: Writer, store: StoreDep, body: RoomRunStart | None = None) -> dict[str, Any]:
    """Run the Data room in the background: the files read (OCR included), then the agents that have a model. Each
    stage's answers are kept per file, so a second run redoes only what is new, unless `redo` names the stage. A run
    that stops for a reason that passes is paused, not failed, and resumes where it stopped (`run:resume`)."""
    room = _room(project_id, principal, store)
    body = body or RoomRunStart()
    stages = agent_jobs.dataroom_stages()
    known = [sid for sid, _label, _agent in stages]
    unknown = sorted({*(body.stages or ()), *body.redo} - set(known))
    if unknown:
        raise HTTPException(status_code=422, detail=f"no stage {', '.join(unknown)}: the stages are {', '.join(known)}")
    if body.files and (missing := sorted(set(body.files) - {f.path for f in room.files()})):
        raise HTTPException(status_code=422, detail=f"no file {', '.join(missing)} in the room")
    if not room.uploads():
        raise HTTPException(status_code=409, detail="nothing to read yet: add the client's files first")
    if jobs.running(store, principal.tenant_id, project_id, "dataroom"):
        raise HTTPException(status_code=409, detail=BUSY)
    # the run's first record is written now, so the page that started it reads it as running at once
    dataroom_runs.begin(store, room, by=principal.user_id, stages=body.stages, redo=body.redo, files=body.files)
    return envelope(_run_view(room, True))


# --- the modeler's word --------------------------------------------------------------------------------------------


class RoomQuestionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card: QuestionCard
    confirmed: bool = False
    reason: str = ""


@router.put(f"{BASE}/question", **ROOM)
def put_dataroom_question(project_id: str, principal: Writer, store: StoreDep, body: RoomQuestionBody) -> dict[str, Any]:
    """The question card as the modeler confirms or edits it (a confirmation is audited with its checklist)."""
    room = _room(project_id, principal, store)
    if not body.card.question.strip():
        raise HTTPException(status_code=422, detail="say what the modelling must answer")
    room.set_question(body.card, by=principal.user_id, confirmed=body.confirmed, reason=body.reason)
    # a run paused at the question goes on with the card the person wrote: the question stage is then done, and the
    # rest of the run reads the card (the audit, 2026-11-28: the run stayed paused until its next rest, or for good)
    if (room.run().get("pause") or {}).get("stage") == "question":
        dataroom_runs.resume(store, principal.tenant_id, project_id, by=principal.user_id, how="now")
    if body.confirmed:
        _draft_brief(room, principal)
        # one question card (D3): the card confirmed here is the question Start holds, confirmed by the same person
        from modeler_project.brief_from_room import confirm_card_in_brief

        confirm_card_in_brief(room.ws, by=principal.user_id)
    return _answer(room, principal)


def _draft_brief(room: DataRoomStore, principal: Principal) -> None:
    """Start's brief drafted from what the room now holds (plan 2026-11-24 §7, B4): the confirmed card, the applications
    decision, what was sent. Drafts only: a person's value is never overwritten. A missing card or brief never fails the
    room's own route."""
    from modeler_project.brief_from_room import RoomError, draft_brief_from_room

    with contextlib.suppress(RoomError):
        draft_brief_from_room(room.ws, by=principal.user_id)


REDRAFT_FAILED_NOTE = ("The inputs were sent and signed, but the brief could not be redrafted from the room. "
                       "Use \"Fill from the Data room\" in the room's \"Question and Context of Use\" section to retry; "
                       "do not send again.")


REFRESH_FAILED_NOTE = ("The inputs were sent and signed, but the inputs page could not be refreshed. Reload it; "
                       "do not send again.")


class RoomChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chosen: str = Field(description="the id of one of the decision's options")
    reason: str = ""


@router.post(f"{BASE}/decisions/{{decision_id:path}}", **ROOM)
def decide_in_dataroom(project_id: str, decision_id: str, principal: Writer, store: StoreDep, body: RoomChoice) -> dict[str, Any]:
    """Choose one of a decision's options, with the reason (a choice other than the suggestion needs one)."""
    # the applications and a study's fed or fasted reach Start's brief as this person's word (P6, J-02): the fields
    # they answer are written in the decider's name, with the decision's id. Nothing else of the brief is drafted, save
    # by code: the studies of a scenario a food decision writes with its id, and a scenario it adds for an arm the brief
    # has none for, with the arm's route, dose, product and population (departure 11). Code's records are saved first, in
    # a version of their own by `code:data-room`, then the decider's: each brief version P6 writes has one writer (the
    # owner, 2026-12-04)
    room = _room(project_id, principal, store)
    view = room_view(room)          # read fresh: a decision added since the cached room was assembled is found
    decision = next((d for d in view.decisions if d.id == decision_id), None)
    if decision is None:
        raise HTTPException(status_code=404, detail="no such decision in the room")
    if body.chosen not in {o.id for o in decision.options}:
        raise HTTPException(status_code=400, detail=f"“{decision.title}” offers no such option")
    if decision.suggested and body.chosen != decision.suggested and not body.reason.strip():   # no suggestion: none to depart from
        raise HTTPException(status_code=422, detail="say why you chose another option than the one suggested")
    if decision_id.startswith(f"{EXCLUDED_BY_HAND}:") and not body.reason.strip():   # T68: out or back, always with why
        raise HTTPException(status_code=422, detail="say why the subject is left out or put back")
    row = room.decide(decision_id, body.chosen, by=principal.user_id, reason=body.reason.strip())
    if projected(decision_id):
        project_decision(room, view, row)
    return _answer(room, principal)


class RoomSettle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: str = Field(min_length=1, max_length=200, description="the room decision the item is about")
    take: Literal["apply", "room", "start"] = Field(description="apply: the room's decision into the brief; room: the "
                                                    "room's value over Start's; start: Start's value as the room's choice")
    path: str = Field(default="", max_length=120, description="the brief field of a two-value item; empty for "
                                                              "not in the brief yet")
    seen: str = Field(pattern=r"^[0-9a-f]{64}$", description="the item's `seen`: what the person was shown")
    value: str = Field(max_length=2000, description="the value the click asks for, as its item showed it: the room's side "
                                                    "for apply and room, Start's side for start")


@router.post(f"{BASE}/settle", **ROOM)
def settle_in_dataroom(project_id: str, principal: Writer, store: StoreDep, body: RoomSettle) -> dict[str, Any]:
    """A click on a Needs you item as it was shown (P6, J-02): [Apply] writes the room's decision into the brief, [Use the
    room's] writes the room's value over Start's, [Keep Start's] records Start's value as the room's choice. Written in
    the clicker's name. An item no longer open writes nothing: 200 when it was settled to the value the click asks for (a
    double click writes nothing more), else 409 (the owner, 2026-12-04). 409 when the item changed since it was shown or
    does not offer the click. Not under `decisions/`, whose path converter would take it."""
    room = _room(project_id, principal, store)
    read = room.decisions()         # then the room: a decide landing after this read refuses the click (the note §3.5)
    view = room_view(room)
    if not projected(body.decision) or not any(d.id == body.decision for d in view.decisions):
        raise HTTPException(status_code=404, detail="no such decision in the room")
    try:
        settle(room, view, read, decision=body.decision, take=body.take, path=body.path, seen=body.seen, value=body.value,
               by=principal.user_id)
    except SettleRefused as exc:    # only a refused click: any other error is not "changed since it was shown"
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _answer(room, principal)


class RoomExclusion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1, max_length=40, description="the subject as the data write it (007 is subject 7)")
    period: str = Field(default="", max_length=40, description="the period the reason is about, as the study names its "
                                                                 "periods; empty: the whole study")
    reason: str = Field(min_length=1, max_length=2000, description="why the subject is left out (a vomiting, a deviation)")
    source: str = Field(min_length=1, max_length=400, description="where it is written: the file, its page or line")


@router.post(f"{BASE}/studies/{{study_id}}/exclusions", **ROOM)
def exclude_in_dataroom(project_id: str, study_id: str, principal: Writer, store: StoreDep,
                        body: RoomExclusion) -> dict[str, Any]:
    """A subject a person leaves out of a study's analysis sets by hand (T68): the modeling, AUC and bioequivalence sets,
    as a subject the client excludes. Stored as the room decision `exclusion:<study>:<subject>` with its period, reason
    and source, audited in the person's name; put back by choosing "in" on that decision, with a reason. 404 for a study
    the room does not show the person; 422 for a subject or period not in its concentration data."""
    room = _room(project_id, principal, store)
    shown = withhold_room(room_view(room), blinded_sources(room.ws))       # read fresh, as D-15 shows it to the person
    study = next((s for s in shown.studies if s.study_id == study_id), None)
    if study is None:
        raise HTTPException(status_code=404, detail="no such study in the room")
    subject = subject_id(body.subject)
    if subject not in next((s.subjects for s in study.sets if s.name == "dosed"), ()):
        raise HTTPException(status_code=422, detail=f"subject {body.subject.strip()} is not in {study_id}'s concentration data")
    period = body.period.strip()
    if period and period not in study.periods:
        raise HTTPException(status_code=422, detail=f"{study_id} has no period {period} (its periods: "
                                                    f"{', '.join(study.periods) or 'none named'})")
    if not body.reason.strip() or not body.source.strip():
        raise HTTPException(status_code=422, detail="say why the subject is left out, and where it is written")
    room.exclude(study_id, subject, period=period, reason=body.reason, source=body.source, by=principal.user_id)
    return _answer(room, principal)


class RoomEntered(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[A-Za-z0-9_.:\-\[\] ]{1,120}$", description="the input it fills (a PK-Sim input's name)")
    label: str = Field(min_length=1, max_length=200)
    value: float | str
    unit: str = Field(default="", max_length=40)
    reason: str = Field(min_length=1, max_length=2000, description="why this value: entered by a person, it needs one")


@router.post(f"{BASE}/entered", **ROOM)
def enter_dataroom_value(project_id: str, principal: Writer, store: StoreDep, body: RoomEntered) -> dict[str, Any]:
    """A value entered by a person, recorded as Entered with the reason."""
    room = _room(project_id, principal, store)
    if not body.reason.strip():
        raise HTTPException(status_code=422, detail="a value entered by a person needs its reason")
    if isinstance(body.value, str) and not body.value.strip():
        raise HTTPException(status_code=422, detail="enter the value")
    room.enter(Value(key=body.key, label=body.label, value=body.value, unit=body.unit, as_written=str(body.value),
                     status="entered"), by=principal.user_id, reason=body.reason.strip())
    return _answer(room, principal)


class RoomWithdrawn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[A-Za-z0-9_.:\-\[\] ]{1,120}$", description="the input whose entered value is taken back")
    reason: str = Field(min_length=1, max_length=2000, description="why it is taken back")


@router.post(f"{BASE}/entered/withdraw", **ROOM)
def withdraw_dataroom_value(project_id: str, principal: Writer, store: StoreDep, body: RoomWithdrawn) -> dict[str, Any]:
    """A value a person entered, taken back (audited as the person's, with the reason): the input is then as the files
    give it, or missing. 404 when no entered value stands for the key."""
    room = _room(project_id, principal, store)
    if not body.reason.strip():
        raise HTTPException(status_code=422, detail="withdrawing an entered value needs its reason")
    try:
        room.withdraw(body.key, by=principal.user_id, reason=body.reason.strip())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="no value entered for this input") from exc
    return _answer(room, principal)


class RoomRequestEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wording: str | None = Field(default=None, max_length=4000)
    status: Literal["open", "not_needed", "answered"] | None = None


@router.patch(f"{BASE}/requests/{{request_id}}", **ROOM)
def edit_dataroom_request(project_id: str, request_id: str, principal: Writer, store: StoreDep,
                 body: RoomRequestEdit) -> dict[str, Any]:
    """A data request's wording to the client, or its status (open, not needed for this question, answered)."""
    room = _room(project_id, principal, store)
    if not any(r.id == request_id for r in room_view(room).requests):     # read fresh, as the decide
        raise HTTPException(status_code=404, detail="no such data request in the room")
    if body.wording is None and body.status is None:
        raise HTTPException(status_code=422, detail="give the wording or the status")
    room.edit_request(request_id, by=principal.user_id, wording=body.wording, status=body.status)
    return _answer(room, principal)


# --- send to the model ---------------------------------------------------------------------------------------------


def _with_unit(value: Any, unit: str | None) -> str:
    text = f"{value:g}" if isinstance(value, float) else str(value)
    return f"{text} {unit}" if unit else text


def _said(withheld: RoomWithheld) -> Callable[[str], str]:
    """How a line of the send (`blocked`, `notes`) is said under D-15: written from the whole room, so while anything is
    withheld a line naming a withheld study is replaced by why it is withheld, and every other line has its digits
    masked, as it may carry such a value without naming its study (T47; security review)."""
    def said(text: str) -> str:
        if not withheld:
            return text
        if withheld.names(text):
            return f"a line about a study {WITHHELD_LINE}"
        return mask(text).replace(mask(WITHHELD_LINE), WITHHELD_LINE)     # the D-15 phrase itself stays legible (T52)
    return said


def _publication(plan: Publication, withheld: RoomWithheld) -> dict[str, Any]:
    """What the send would write, as the reader may see it: a value read from a file D-15 withholds is not shown, and
    its lines are said as `_said` says them (T47; security review); a blinded study's arms are not in the plan (T52)."""
    line = _said(withheld)

    return {"evidence": [{"target": e.target, "value": "withheld until the MAP is signed (D-15)"
                          if withheld.file(e.source.doc_sha256) else _with_unit(e.value, e.unit)} for e in plan.evidence],
            "datasets": [{"target": str(d.study.get("study_id", d.id)),
                          "value": f"{' and '.join(s.name for s in d.series)}, N = {d.study.get('n', '')}"} for d in plan.datasets],
            "blocked": [line(b) for b in plan.blocked], "notes": [line(n) for n in plan.notes]}


def _sent(room: DataRoomStore, principal: Any, store: ProjectStore) -> dict[str, Any] | None:
    """The room's latest send, as the send card says it: "Sent by <name> at <time>" (T70, 12-04 F-26)."""
    sends = room.publications()
    if not sends:
        return None
    last = sends[-1]
    written = last.get("written") or {}
    by = str(last.get("by", ""))
    return PublicationSent(publication=str(last.get("id", "")), at=str(last.get("at", "")),
                           by=str(last.get("by_name") or _people(principal, store).get(by, by)),
                           evidence=int(written.get("evidence", 0)), datasets=int(written.get("datasets", 0)),
                           manifestation=str(last.get("manifestation", ""))).model_dump(mode="json")


@router.get(f"{BASE}/publication", **answers(RoomPublication))
def get_dataroom_publication(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """What "Send to the model" would send now (evidence items and observed datasets), what blocks it (a study already
    in the project through Delivery or Inputs too), and what is sent otherwise than the files might suggest (what the
    checklists' new items add among it); nothing is written. `last`: the room's latest send, who made it and when."""
    room = _room(project_id, principal, store)
    hidden = blinded_sources(room.ws)
    view, plan, _additions = _send_plan(room, hidden, by=principal.user_id)
    return envelope({**_publication(plan, withheld_of(view, hidden)), "last": _sent(room, principal, store)})


def _send_plan(room: DataRoomStore, hidden: Any, *, by: str) -> tuple[DataRoomView, Publication, list[Addition]]:
    """The room as a send now would take it, and the send's plan. An additive reading waiting (the checklists gained
    items; spec §5.3: taken at the next send, never before) stands in place of the project's, and the notes say what it
    adds; nothing is written here. A block that only what it adds raises says so: such a reading can be accepted first,
    to settle it in the room."""
    additions = waiting_additions(room)
    if not additions:
        view = room_of(room)
        return view, plan_publication(view, by=by, ws=room.ws, hidden=hidden), additions
    view = room_view(room, {a.sha256: a.extraction for a in additions})
    plan = plan_publication(view, by=by, ws=room.ws, hidden=hidden)
    withheld = withheld_of(view, hidden)
    blocked = plan.blocked
    if blocked and set(blocked) - set(plan_publication(room_of(room), by=by, ws=room.ws, hidden=hidden).blocked):
        blocked = (*blocked, "this comes from what the send would add to "
                   + ", ".join(a.path for a in additions) + ": accept those readings first, to settle it in the room")
    notes = (*addition_notes(additions, lambda sha: bool(withheld.file(sha))), *plan.notes)
    return view, plan.model_copy(update={"blocked": blocked, "notes": notes}), additions


class RoomPublish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=2000, description="why the inputs are sent now (kept with the signature)")
    intent: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9-]{8,64}$",
        description="the press this request is (T70): one id per press of \"Send to the model\", the same each time that "
                    "request is sent again (the step-up's retry, a browser's resend of a request whose answer was lost). "
                    "A request with the intent of a send already made is answered with that send: nothing is written or "
                    "signed again")


def _repeated(record: dict[str, Any], said: Callable[[str], str]) -> dict[str, Any]:
    """The answer to a press sent again: its publication, as first answered (the notes as the room says them now), with
    nothing written or signed (T70)."""
    written = record.get("written") or {}
    return envelope({**{k: int(written.get(k, 0)) for k in ("evidence", "datasets", "skipped", "superseded")},
                     "publication": str(record.get("id", "")), "basis_sha256": str(record.get("basis_sha256", "")),
                     "notes": [said(n) for n in (record.get("basis") or {}).get("notes", [])],
                     "signature_id": str(record.get("signature_id", "")),
                     "manifestation": str(record.get("manifestation", "")), "repeated": True})


@router.post(f"{BASE}/publish", **answers(RoomPublished))
def publish_dataroom(project_id: str, principal: Writer, store: StoreDep, settings: SettingsDep,
                     body: RoomPublish) -> dict[str, Any]:
    """Send the room's confirmed inputs to the model: compound and release values as accepted evidence, each arm's mean
    profile as an accepted observed dataset, so Review & sign starts from them. Signed with the token's recent step-up
    (403 `STEP_UP_REQUIRED`); refused (409 with every reason, nothing signed) while anything blocks it. Sending again
    adds only what changed, and what it replaces is rejected, superseded by this publication. What the send rested on
    (the confirmed question, the applications, every decision with its reason, the open data requests, the NCA values
    the data do not reproduce, the means' BLQ convention) is kept as the publication's record
    (`dataroom/publications/<id>.json`), and the signature covers its sha256. Once the send is stored, a failure of the brief redraft or the inputs refresh
    still answers 200 with the stored result and says so in `notes` (use "Fill from Data room" to retry); it is logged.
    One press is one send (T70): a request carrying the `intent` of a send already made is answered with that send
    (`repeated`), nothing written or signed again; the same intent from another person is refused (409)."""
    room = _room(project_id, principal, store)
    if not body.reason.strip():
        raise HTTPException(status_code=422, detail="say why the inputs are sent now")
    # T70: one press is one send. The press sent again (T66 R-22: one press, three signed publications) is answered with
    # the send it made, whatever the room holds since; checking for it and sending are one step per room
    with room.sending():
        return _publish(room, principal, store, settings, body)


def _publish(room: DataRoomStore, principal: Principal, store: ProjectStore, settings: Settings,
             body: RoomPublish) -> dict[str, Any]:
    project_id = room.ws.project_id
    by, reason = principal.user_id, body.reason.strip()
    # D-15: a blinded study's arms are not written (T52); the lines are written from the whole room, and while anything
    # is withheld, their digits are masked (T47)
    hidden = blinded_sources(room.ws)
    view, plan, additions = _send_plan(room, hidden, by=by)
    said = _said(withheld_of(view, hidden))
    if body.intent and (earlier := room.sent(body.intent)) is not None:
        if earlier.get("by") != by:
            raise HTTPException(status_code=409, detail="this press is another person's send: press Send again")
        return _repeated(earlier, said)
    if plan.blocked:
        blocked = [said(b) for b in plan.blocked]
        raise HTTPException(status_code=409, detail={"code": "NOT_READY", "message": "not sent to the model: "
                                                     + " · ".join(blocked), "blocked": blocked})
    ensure_step_up(principal)       # the signature comes from the token's recent step-up, never a password
    # no blinded study's details (T61); the frozen readings its extractions came from (T79), those this send takes among
    # them (T80)
    readings = sent_readings(room) | {a.sha256: a.reading.reading_id for a in additions}
    basis = publication_basis(view, plan, hidden=hidden, readings=readings, question=room.question_record())
    digest = basis_sha256(basis)
    pub_id = publication_id()
    record = json.dumps({"evidence": [e.id for e in plan.evidence], "datasets": [d.id for d in plan.datasets],
                         "publication": pub_id, "basis_sha256": digest}, sort_keys=True)
    signature = sign_after_step_up(signer=Signer(user_id=by, printed_name=principal.printed_name),
                                   meaning=SignatureMeaning.REVIEWED, record_type="dataroom-publication",
                                   record_id=f"{project_id}/dataroom/publication/{pub_id}",
                                   record_sha256=hashlib.sha256(record.encode()).hexdigest(), acr=principal.acr or "")
    record_signature(settings, principal.tenant_id, signature)
    for a in additions:        # signed: the project takes the readings the send was planned with (spec §5.3), audited
        take_reading(room, a.reading, by=by, reason=f"taken at the send {pub_id}: what the checklists now also ask")
    try:
        written = publish(room.ws, view, by=by, reason=reason, hidden=hidden, publication=pub_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=said(str(exc))) from exc      # said under D-15, as the plan's lines
    room.put_publication(pub_id, publication_record(pub_id, basis=basis, plan=plan, written=written, by=by, reason=reason,
                                                    signature_id=signature.signature_id, signed_record=record,
                                                    intent=body.intent or "", by_name=principal.printed_name,
                                                    manifestation=signature.manifestation()))
    counts = {k: written[k] for k in ("evidence", "datasets", "skipped", "superseded")}
    room.audit(actor=by, action="dataroom.publish", resource_id=f"publication/{pub_id}",
               after={**counts, "superseded_ids": written["superseded_evidence"] + written["superseded_datasets"],
                      "basis_sha256": digest, "signature_id": signature.signature_id}, reason=reason)
    notes = [said(n) for n in plan.notes]
    # the send is stored and signed from here: a failure below must not answer an error, which invites a duplicate send
    try:
        _draft_brief(room, principal)  # before the inputs are refreshed, so their readiness reads the new brief
    except Exception:
        log.exception("brief redraft failed after the send was stored (project %s, publication %s)", project_id, pub_id)
        notes.append(REDRAFT_FAILED_NOTE)
    try:
        refresh_inputs(room.ws, by=by)  # the inputs follow every change (redesign §3.2)
    except Exception:
        log.exception("inputs refresh failed after the send was stored (project %s, publication %s)", project_id, pub_id)
        notes.append(REFRESH_FAILED_NOTE)
    return envelope({**counts, "publication": pub_id, "basis_sha256": digest, "notes": notes,
                     "signature_id": signature.signature_id, "manifestation": signature.manifestation(), "repeated": False})


# --- frozen readings: re-reading on purpose (plan 2026-12-11 §T80) -------------------------------------------------


def _readings(room: DataRoomStore, principal: Any, store: ProjectStore) -> dict[str, Any]:
    """Each file the project uses a frozen reading of, with what it could take instead. No value of a file is in it
    (D-15 needs nothing left out)."""
    readings, project = ReadingStore(room.ws), room.ws.project_id
    names = _people(principal, store)
    files = []
    for f in room.files():
        if f.duplicate_of or f.same_content_as or (used := readings.used(f.sha256, project)) is None:
            continue
        counts = Counter(s.state for s in used.items)
        waiting = readings.waiting_additive(f.sha256, project)
        doc = room.doc(f.sha256)
        files.append({
            "path": f.path, "sha256": f.sha256, "reading_id": used.reading_id, "kind": used.kind,
            "reader_version": used.reader.reader_version, "items": {s: counts[s] for s in get_args(ItemState)},
            "newer_readings": [{"reading_id": r.reading_id, "kind": r.kind, "reader_version": r.reader.reader_version,
                                "read_at": r.read_at.isoformat(), "by": names.get(r.by, r.by)}
                               for r in readings.newer(f.sha256, project)],
            "additive_waiting": waiting.reading_id if waiting is not None else "",
            "newer_reader": doc is not None
            and agent_jobs.reader_version_now(doc, ocr=bool(f.ocr_pages)) != used.reader.reader_version})
    return {"files": files}


def _reading(room: DataRoomStore, sha256: str, reading_id: str) -> FileReading:
    """A reading of this content the project may see: never another project's imported one (it is that project's), nor a
    correction whose signed record is missing (it is never used, plan T81)."""
    readings = ReadingStore(room.ws)
    got = readings.get(sha256, reading_id)
    if (got is None or (got.kind == "imported" and got.project != room.ws.project_id)
            or (got.kind == "correction" and reading_id not in {r["reading_id"] for r in readings.corrections(sha256)})):
        raise HTTPException(status_code=404, detail=f"no reading {reading_id} of this file")
    return got


def _readable(room: DataRoomStore, sha256: str, *readings: FileReading) -> FileView:
    """A delivered file whose `readings` the reader may see: `_file`'s D-15 rule, applied also to the room as it would
    be with each reading taken, since another reading may hold a blinded study's value the project's does not."""
    file = _file(room, sha256)
    hidden = blinded_sources(room.ws)
    for reading in readings if hidden else ():
        view = room_view(room, {sha256: to_extraction(reading, file.path)})
        if (by := withheld_file(view, hidden, sha256)) is not None:
            raise _blinded(by)
    return file


@router.get(f"{BASE}/readings", **answers(RoomReadings))
def get_dataroom_readings(project_id: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """The frozen reading the project uses for each file, how its checklist items ended, the readings frozen since, whether
    one with newly asked items waits for the next send, and whether the file would be read otherwise now."""
    return envelope(_readings(_room(project_id, principal, store), principal, store))


@router.post(f"{BASE}/readings/{{sha256}}:reread", status_code=202, **answers(RoomRun))
def reread_dataroom_file(project_id: str, sha256: str, principal: Writer, store: StoreDep) -> dict[str, Any]:
    """Read a file again with the reader as it is now, as a run (`GET run`). The new reading is kept beside the one the
    project uses; nothing changes until a person accepts it. 409 while a run runs or is paused, and for a file no model
    has read."""
    room = _room(project_id, principal, store)
    file = _readable(room, sha256)
    if file.same_content_as:        # the run reads one of two copies of a text, never this one
        raise HTTPException(status_code=409, detail=f"this file says what {file.same_content_as} says: read that one again")
    known = room.extraction(sha256)
    if ReadingStore(room.ws).used(sha256, project_id) is None and (known is None or known[1].get("agent") == "code"):
        raise HTTPException(status_code=409, detail="no model has read this file yet: there is nothing to read again")
    if jobs.running(store, principal.tenant_id, project_id, "dataroom"):
        raise HTTPException(status_code=409, detail=BUSY)
    if room.run().get("state") == "paused":       # a new run would take the paused one's place
        raise HTTPException(status_code=409, detail="a run is paused: resume it first")
    dataroom_runs.begin(store, room, by=principal.user_id, stages=["extract"], files=[file.path], reread=True)
    return envelope(_run_view(room, True))


@router.get(f"{BASE}/readings/{{sha256}}/diff", **answers(RoomReadingDiff))
def get_dataroom_reading_diff(project_id: str, sha256: str, principal: Reader, store: StoreDep,
                              base: Annotated[str, Query(description="the reading compared from")],
                              new: Annotated[str, Query(description="the reading compared with it")]) -> dict[str, Any]:
    """What reading `new` of a file gives otherwise than reading `base`: facts added, removed and changed, checklist
    items whose outcome differs, and tables."""
    room = _room(project_id, principal, store)
    _file(room, sha256)
    old, then = _reading(room, sha256, base), _reading(room, sha256, new)
    file = _readable(room, sha256, old, then)
    return envelope({"sha256": sha256, "path": file.path, "base": base, "new": new,
                     "diff": reading_diff(old, then).model_dump(mode="json")})


class RoomReadingAccept(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reading_id: str = Field(description="the reading of this file the project uses from now on")
    reason: str = Field(description="why it is taken")


@router.post(f"{BASE}/readings/{{sha256}}:accept", **answers(RoomReadings))
def accept_dataroom_reading(project_id: str, sha256: str, principal: Writer, store: StoreDep,
                            body: RoomReadingAccept) -> dict[str, Any]:
    """Use another reading of a file from now on (audited, with the reason): the project's facts of the file become that
    reading's. 409 while a run runs, for the reading already used, and for one made from other lines of the file."""
    room = _room(project_id, principal, store)
    _file(room, sha256)
    if not body.reason.strip():
        raise HTTPException(status_code=422, detail="say why this reading is taken")
    reading = _reading(room, sha256, body.reading_id)
    file = _readable(room, sha256, reading)
    if jobs.running(store, principal.tenant_id, project_id, "dataroom"):
        raise HTTPException(status_code=409, detail=BUSY)
    with room.sending():           # never in the middle of a send, which takes readings too
        used = ReadingStore(room.ws).used(sha256, project_id)
        if used is None:
            raise HTTPException(status_code=409, detail="the project uses no reading of this file yet: run the room")
        if used.reading_id == reading.reading_id:
            raise HTTPException(status_code=409, detail=f"the project already uses reading {reading.reading_id}")
        doc = room.doc(sha256)
        if reading.kind != "imported" and doc is not None and not same_lines(reading, doc, ocr=bool(file.ocr_pages)):
            raise HTTPException(status_code=409, detail=f"reading {reading.reading_id} was made from other lines of this "
                                                        "file (another parser or OCR setting): read it again instead")
        take_reading(room, reading, by=principal.user_id, reason=body.reason.strip())
    return envelope(_readings(room, principal, store))


class RoomReadingCorrect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reading_id: str = Field(pattern=r"^r\d{3,}$", description="the reading corrected: the one the project uses")
    changes: list[FactCorrection] = Field(min_length=1, max_length=50, description=(
        "each fact corrected under its checklist item (\"\" for a fact of no item): `before`, a fact of that reading as "
        "it gives it (null: the reader missed it), and `after`, what the file says, the person's (`how` \"person\"; "
        "null: the file does not state it)"))
    reason: str = Field(max_length=2000, description="why: what the file says, and where (kept with the signature)")


@router.post(f"{BASE}/readings/{{sha256}}/corrections", **answers(RoomReadingCorrected))
def correct_dataroom_reading(project_id: str, sha256: str, principal: Writer, store: StoreDep, settings: SettingsDep,
                             body: RoomReadingCorrect) -> dict[str, Any]:
    """Correct the reading the project uses of a file ("the file says 22, not 24"; spec 2026-12-10 §5.1, plan 2026-12-11
    §T81): a new reading, never an edit in place, which the project uses from now on; another project is offered it, as
    a re-read. A disagreement a person settles is a correction. Every correction is signed with the token's recent
    step-up (403 `STEP_UP_REQUIRED`), never a password: the signature covers the correction's record (the reading
    corrected, each fact before and after, who and why), which the file's corrections.jsonl keeps whole, and the
    correction is on the audit chain. 409 while a run runs, for a reading the project does not use, while a reading with
    what the checklists now also ask waits for the file, and for a file D-15 withholds (`BLINDED`), judged also on what
    the corrected reading would hold; 422 for a change the reading does not allow (a fact it does not hold, an item it
    did not ask, a table, an imported reading). Nothing is signed or written when it is refused."""
    room = _room(project_id, principal, store)
    _file(room, sha256)
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(status_code=422, detail="say why: what the file says, and where")
    base = _reading(room, sha256, body.reading_id)
    if jobs.running(store, principal.tenant_id, project_id, "dataroom"):
        raise HTTPException(status_code=409, detail=BUSY)
    readings, by = ReadingStore(room.ws), principal.user_id
    with room.sending():           # never in the middle of a send or another change of the project's readings
        used = readings.used(sha256, project_id)
        if used is None:
            raise HTTPException(status_code=409, detail="the project uses no reading of this file yet: run the room")
        if used.reading_id != base.reading_id:
            raise HTTPException(status_code=409, detail=f"the project uses reading {used.reading_id} of this file: "
                                                        "correct that one")
        if (waiting := readings.waiting_additive(sha256, project_id)) is not None:
            raise HTTPException(status_code=409, detail=f"reading {waiting.reading_id}, with what the checklists now also "
                                                        "ask, waits for this file: accept it first, then correct it")
        try:
            made = corrected(base, body.changes, by=by, why=reason)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        _readable(room, sha256, base, made)
        ensure_step_up(principal)  # the signature comes from the token's recent step-up, never a password
        digest = correction_sha256(correction_record(base, body.changes, project=project_id, by=by, why=reason))
        signature = sign_after_step_up(signer=Signer(user_id=by, printed_name=principal.printed_name),
                                       meaning=SignatureMeaning.AUTHORED, record_type="dataroom-reading-correction",
                                       record_id=f"{project_id}/dataroom/readings/{sha256}/corrections/{digest[:16]}",
                                       record_sha256=digest, acr=principal.acr or "")
        record_signature(settings, principal.tenant_id, signature)    # before the correction is applied: a refusal stops it
        new = correct_reading(room, sha256, base.reading_id, body.changes, by=by, why=reason,
                              signature_id=signature.signature_id)
    return envelope({**_readings(room, principal, store), "reading_id": new.reading_id, "based_on": base.reading_id,
                     "signature_id": signature.signature_id, "manifestation": signature.manifestation()})


# --- the source viewer ---------------------------------------------------------------------------------------------

_copies: _Memo[str, bytes | None] = _Memo(4)                      # sha256 -> the reading copy (a PDF), None: no pages
_pages: _Memo[tuple[str, int, float], bytes] = _Memo(32)          # (sha256, page, scale) -> the page as a PNG


def _file(room: DataRoomStore, sha256: str) -> FileView:
    """A delivered file the reader may open. A file that holds the values of a study blinded until the MAP is signed
    (D-15, `dataroom.withheld`: the rule Inputs follows) is not served, its pages and parts neither: 409 BLINDED, naming
    the studies (T47; T18 audit §9.2.10)."""
    found = next((f for f in room.files() if f.sha256 == sha256 and not f.duplicate_of), None)
    if found is None:
        raise HTTPException(status_code=404, detail="no such file in the room")
    hidden = blinded_sources(room.ws)
    by = withheld_file(room_of(room), hidden, sha256) if hidden else None
    if by is not None:
        raise _blinded(by)
    return found


def _blinded(by: tuple[str, ...]) -> HTTPException:
    return HTTPException(status_code=409, detail={"code": "BLINDED", "blinded_by": list(by), "message": (
        f"this file holds the values of {', '.join(by) or 'a study'}, blinded until the MAP is signed (D-15): it is "
        "not served until then, its pages and parts neither")})


def _parts(room: DataRoomStore, file: FileView) -> list[Part]:
    doc = room.doc(file.sha256)
    return document_parts(doc) if doc is not None else []


@router.get(f"{BASE}/files/{{sha256}}", **answers(SourceFile))
def get_dataroom_file(project_id: str, sha256: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """A delivered file as the source viewer opens it: its pages with their size in points, or its parts of lines."""
    room = _room(project_id, principal, store)
    file = _file(room, sha256)
    parts = _parts(room, file)
    return envelope({"sha256": file.sha256, "name": file.name, "path": file.path, "kind": file.kind,
                     "pages": [{"page": p.page, "width": p.width or 0.0, "height": p.height or 0.0}
                               for p in parts if p.page is not None],
                     "parts": [p.name for p in parts if p.page is None]})


@router.get(f"{BASE}/files/{{sha256}}/pages/{{page}}.png", **PNG)
def get_dataroom_page(project_id: str, sha256: str, page: int, principal: Reader, store: StoreDep,
             scale: Annotated[float, Query(ge=0.5, le=4.0)] = 1.5) -> Response:
    """One page of a delivered file drawn as it was read: the reading copy (a PDF turned upright, an image as a scan)
    made again from the file's bytes, so a chip's box falls where it is drawn."""
    room = _room(project_id, principal, store)
    file = _file(room, sha256)

    def copy() -> bytes | None:
        try:
            return reading_pdf(file.name, room.file_bytes(file.sha256))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="the file's bytes are not in the store") from exc

    pdf = _copies.get(file.sha256, copy)
    if pdf is None:
        raise HTTPException(status_code=404, detail=f"{file.name} is read as lines, not pages: open its parts")

    def draw() -> bytes:
        try:
            return page_png(pdf, page, scale=scale)
        except IndexError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    png = _pages.get((file.sha256, page, scale), draw)
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, no-store"})   # a file blinded later is refused on the next look (T47)


@router.get(f"{BASE}/files/{{sha256}}/parts/{{part:path}}", **answers(SourcePart))
def get_dataroom_part(project_id: str, sha256: str, part: str, principal: Reader, store: StoreDep) -> dict[str, Any]:
    """One part of a delivered file (a sheet, a Word or text body, a page's lines), numbered as the agents read it."""
    room = _room(project_id, principal, store)
    found = next((p for p in _parts(room, _file(room, sha256)) if p.name == part), None)
    if found is None:
        raise HTTPException(status_code=404, detail="the file has no such part")
    return envelope({"sha256": sha256, "name": found.name,
                     "lines": [{"number": ln.number, "cells": [{"text": c.text, "ref": c.ref, "box": c.box} for c in ln.cells]}
                               for ln in found.lines]})
