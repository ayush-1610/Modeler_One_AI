"""The Data room's answers beside the room itself (plan 2026-11-21 v2 §9 "API"): its uploads, its background run, the
frozen readings its files are read through, and the source viewer's file, part and page. The room is the engine's own
model (`modeler_project.dataroom.DataRoomView`).
"""

from __future__ import annotations

from typing import Literal

from modeler_api.views.common import View
from modeler_project.dataroom.file_readings import ReadingDiff, ReadingKind


class RoomUpload(View):
    """One upload as stored: a file or an archive, its bytes in the project's blobs."""

    name: str
    sha256: str
    size_bytes: int
    by: str
    at: str


class RoomUploads(View):
    uploads: list[RoomUpload]


class RoomUploaded(View):
    """What an upload added: `added` the uploads of this request (a file sent twice is stored once), `uploads` all."""

    added: list[RoomUpload]
    uploads: list[RoomUpload]


class RoomRunStage(View):
    id: str
    label: str
    agent: str                       # the console's agent that does it (A6 … A10), "" for code
    state: Literal["waiting", "running", "done", "skipped", "failed", "paused"]
    done: int
    total: int
    note: str


class RoomRunPause(View):
    """Why and where a run paused (plan 2026-11-24 §4), and when it resumes by itself. `provider_unavailable`: no model of
    an agent's chain could answer (it resumes after 10, then 20, then 40 minutes; then `resume_at` is null and a person
    resumes it); `budget_cap`: a paid model's cap is reached (it resumes when the cap is raised or the agent switched
    to a free model); `no_model`: the agent's chosen model cannot be used (it resumes when it is set up);
    `interrupted`: the server stopped during the run (a deploy, a restart), and it resumes when the server is up again.
    An administrator's change of a model, a key or the cap resumes it at once; nothing finished is read again. `kind`:
    the failure's kind when a model failed (`key`, `model`, `quota`, `request` for a `no_model` pause; `timeout`,
    `connect`, `daily`, `server`, `refusal` for a provider that did not answer; empty otherwise), so the page says what
    to fix (Admin → Keys for a refused key or a spent account, Admin → Models for the model) without reading the words
    (the review of plan 2026-11-28-one-journey P21)."""

    reason: Literal["provider_unavailable", "budget_cap", "no_model", "interrupted"]
    said: str                        # the reason in a plain sentence
    detail: str                      # the provider's own words, when there are any
    stage: str                       # the stage it stopped in
    where: str                       # that stage as the page says it ("extraction")
    per_file: bool                   # a stage that goes file by file: `done` of `total` files
    done: int
    total: int
    at: str
    resume_at: str | None            # when it resumes by itself; null: it waits for a change or a person
    kind: str                        # the failure's kind (`modeler_agents.llm.failure_kind`); empty for a pause before it


class RoomRun(View):
    """The Data room's background run (`modeler_agents.dataroom.run_room`): each stage with its live counts and note,
    and, for a paused run, why and where it paused (`pause`)."""

    state: Literal["idle", "running", "done", "failed", "paused"]
    stages: list[RoomRunStage]
    agents: dict[str, str]           # agent -> provider/model it ran on
    error: str
    started_at: str | None
    finished_at: str | None
    pause: RoomRunPause | None


class RoomRunEstimateAgent(View):
    agent: str
    provider: str                    # "" when the agent has no model
    model: str
    paid: bool


class RoomRunSlotEstimate(View):
    """The slot stage's share of the estimate (T59): read from the recorded calibration run, `calibrated` false when none is
    recorded (then nothing is counted and `minutes` is null)."""

    calibrated: bool
    files: int
    minutes: float | None
    usd: float
    basis: str
    calls: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    agent_minutes: float | None = None
    lookups: int | None = None
    lookup_minutes: float | None = None
    calibration: dict[str, str | int] | None = None


class RoomRunReaderEstimate(View):
    """A first reading's share of the estimate (T79): each file still to read is read into its frozen reading in several
    conversations (its checklist's groups, a second reading of the required items, an open pass), each counted as one
    A8 extraction of the calibration run. Not measured yet (`calibrated` false); a file with a frozen reading costs
    nothing and is not counted."""

    calibrated: bool
    conversations_low: int
    conversations_high: int
    basis: str


class RoomRunEstimate(View):
    """What the next run is expected to cost on paid models (`modeler_agents.dataroom.cost`; plan 2026-11-24 §2.4), from
    the files still to read and their sizes: tokens ≈ characters / 4, per file 8.5 to 10 calls and 9,000 to 13,000
    output tokens (measured, §2.2), each agent's measured share at its model's list price. `paid` false: no agent starts on a
    paid model, and the run costs nothing in dollars. The caps a paid run stops at, and this month's paid spend."""

    paid: bool
    files: int
    characters: int
    calls_low: int
    calls_high: int
    input_tokens_low: int
    input_tokens_high: int
    output_tokens_low: int
    output_tokens_high: int
    usd: float
    usd_low: float
    usd_high: float
    agents: list[RoomRunEstimateAgent]
    slots: RoomRunSlotEstimate
    reader: RoomRunReaderEstimate | None = None
    basis: str
    run_cap_usd: float
    month_cap_usd: float
    month_spent_usd: float


class SourcePage(View):
    page: int
    width: float                     # points: a chip's box (points, top-left origin) is drawn on this
    height: float


class SourceFile(View):
    """A delivered file as the source viewer opens it: its pages (with their size) or its parts of lines."""

    sha256: str
    name: str
    path: str
    kind: str
    pages: list[SourcePage]
    parts: list[str]


class SourceCell(View):
    text: str
    ref: str                         # a sheet cell's A1 address, a Word table cell (t1/r2/c3), a paragraph
    box: tuple[float, float, float, float] | None   # a page cell: its words' box, points, top-left origin


class SourceLine(View):
    number: int
    cells: list[SourceCell]


class SourcePart(View):
    """One part of a file (a sheet, a Word or text body, a page's lines), numbered as the agents read it."""

    sha256: str
    name: str
    lines: list[SourceLine]


class PublicationItem(View):
    target: str                      # the input it sets: a CPF id (phys.mw, form.<name>.weibull.t50) or a dataset's study
    value: str                       # as it will be sent, with its unit


class PublicationSent(View):
    """The room's latest send (T70, 12-04 F-26): who sent it, when, and what it wrote, so the send card says "Sent by …
    at …" and offers "Send again"."""

    publication: str                 # its record: dataroom/publications/<publication>.json
    at: str                          # when it was sent, ISO 8601 UTC
    by: str                          # who sent it, by name as the people list names them
    evidence: int                    # items written
    datasets: int
    manifestation: str               # the signature as printed ("" for a send recorded before T70)


class RoomPublication(View):
    """What "Send to the model" would send now (`modeler_project.dataroom.publish.plan_publication`, nothing written),
    what keeps it from being sent, and what is sent otherwise than the files might suggest (a fasted arm's meals left
    out, water not stated, a release a Weibull curve does not describe), in words; and the room's latest send."""

    evidence: list[PublicationItem]
    datasets: list[PublicationItem]
    blocked: list[str]
    notes: list[str]
    last: PublicationSent | None     # the latest send; None before the first


class RoomPublished(View):
    """What was sent, signed: items written, items already in the project (skipped), the Data room's earlier items it
    replaced (superseded), the publication whose record keeps what the send rested on, and the signature."""

    evidence: int
    datasets: int
    skipped: int
    superseded: int
    publication: str                 # its record: dataroom/publications/<publication>.json
    basis_sha256: str                # of the record's basis, which the signature covers
    notes: list[str]
    signature_id: str
    manifestation: str
    repeated: bool                   # this press was sent already: its publication is answered again, nothing signed (T70)


class RoomItemCounts(View):
    """A reading's checklist items by what became of them."""

    read: int
    not_in_file: int
    readings_disagree: int
    unreadable: int


class RoomNewerReading(View):
    """A reading of a file frozen after the one the project uses; the project takes it only on a person's word."""

    reading_id: str
    kind: ReadingKind
    reader_version: str
    read_at: str
    by: str


class RoomFileReading(View):
    """The frozen reading a project uses for one file (plan 2026-12-11 §T80), and what it could take instead."""

    path: str
    sha256: str
    reading_id: str                  # the reading the project uses
    kind: ReadingKind
    reader_version: str
    items: RoomItemCounts
    newer_readings: list[RoomNewerReading]
    additive_waiting: str            # the reading with newly asked items the next send takes; "" when none
    newer_reader: bool               # the file would be read otherwise now (reader or checklists changed): offer a re-read


class RoomReadings(View):
    """Every file of the room the project uses a frozen reading of."""

    files: list[RoomFileReading]


class RoomReadingCorrected(View):
    """A correction made (plan 2026-12-11 §T81): the new reading the project uses from now on, the reading it corrects,
    the signature it was made under, and every file's reading as `GET readings` gives them."""

    reading_id: str
    based_on: str
    signature_id: str
    manifestation: str
    files: list[RoomFileReading]


class RoomReadingDiff(View):
    """What reading `new` of a file gives otherwise than reading `base`."""

    sha256: str
    path: str
    base: str
    new: str
    diff: ReadingDiff

