"""Reading a project's uploads into the Data room (plan 2026-11-21 v2 §5 stage 1): every file read once per reader
version, in parallel, scans by our OCR engine; a file already read (same bytes, same reader) is not read again.
"""

from __future__ import annotations

import hashlib
import logging
import multiprocessing
import os
import traceback
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import PurePosixPath

from modeler_intake.room import RoomFile, expand_uploads, mark_duplicates, read_file
from modeler_intake.source import SOURCE_VERSION
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.model import FileView
from modeler_project.dataroom.store import DataRoomStore

log = logging.getLogger(__name__)


def raised_at(exc: BaseException) -> str:
    """An error for the server's log, which every tenant shares: its type and where it was raised, never its words (they
    may quote the file) nor the source lines."""
    errors, seen = [], set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        at = " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}"
                        for f in reversed(traceback.extract_tb(exc.__traceback__)[-8:]))
        errors.append(f"{type(exc).__name__} at {at}")
        exc = exc.__cause__ or exc.__context__                                  # type: ignore[assignment]
    return "; from ".join(errors)


def _read_one(args: tuple[str, bytes, bool]) -> RoomFile:
    path, data, use_ocr = args
    ocr = None
    if use_ocr:
        from modeler_intake.ocr import RapidOcr

        ocr = RapidOcr()
    try:
        return read_file(path, data, ocr=ocr)
    except Exception as exc:  # noqa: BLE001 - one file never ends the delivery's reading (T95): it is unreadable, with why
        sha = hashlib.sha256(data).hexdigest()
        log.error("a delivered file could not be read: %s…: %s", sha[:12], raised_at(exc))
        name = PurePosixPath(path.replace("\\", "/")).name
        return RoomFile(path=path, name=name, sha256=sha, size_bytes=len(data), kind="other",
                        read_as=name, state="unreadable", reason=f"the file could not be read ({type(exc).__name__})")


def own_document(store: DataRoomStore, file: FileView, doc: SourceDocument) -> SourceDocument:
    """The file's stored document, used only when it names the content it is filed under. One that names other content
    (stored by a reader before 2026-12-11 from the copy it made of an image, a turned PDF or a re-delimited export) is
    read again from the file's bytes and stored in its place (T95), so a stage that starts after the read stage gets it
    too. KeyError when the project no longer holds the bytes."""
    if doc.file_sha256 == file.sha256:
        return doc
    room = _read_one((file.path, store.file_bytes(file.sha256), bool(file.ocr_pages)))
    if room.document is None:
        raise ValueError(room.reason or "the file could not be read again")
    store.put_doc(file.sha256, room.document)
    return room.document


def file_view(room: RoomFile) -> FileView:
    view = FileView(path=room.path, name=room.name, sha256=room.sha256, kind=room.kind, pages=room.pages,
                    ocr_pages=room.ocr_pages, turned_pages=room.turned_pages, state=room.state, reason=room.reason,
                    duplicate_of=room.duplicate_of, same_content_as=room.same_content_as)
    # the file's own checks, made while its document is at hand (slice 5d): the room loads only extracted documents
    if room.document is not None and room.duplicate_of is None:
        from modeler_project.dataroom.detectors import personal_data

        if found := personal_data([view], {room.sha256: room.document}):
            view = view.model_copy(update={"checks": tuple(found)})
    return view


def read_uploads(store: DataRoomStore, *, use_ocr: bool = True, workers: int | None = None,
                 progress: Callable[[int, int, str], None] | None = None) -> list[FileView]:
    """Read every upload of the project (archives unpacked) and store the files and their documents."""
    uploads = [(u["name"], store.upload_bytes(u["sha256"])) for u in store.uploads()]
    expanded, unreadable = expand_uploads(uploads)
    known = {f.sha256: f for f in store.files()}
    todo: list[tuple[str, bytes]] = []
    cached: dict[str, RoomFile] = {}
    seen: set[str] = set()
    for path, data in expanded:
        sha = hashlib.sha256(data).hexdigest()
        if sha in seen:
            continue
        seen.add(sha)
        doc = store.doc(sha) if sha in known else None
        # a document stored naming the copy it was read from (before 2026-12-11) is read again
        if doc is not None and doc.parser_version.startswith(f"{SOURCE_VERSION}+") and doc.file_sha256 == sha:
            f = known[sha]
            cached[sha] = RoomFile(path=path, name=f.name, sha256=sha, size_bytes=len(data), kind=f.kind, read_as=f.name,
                                   state=f.state, reason=f.reason, pages=f.pages, ocr_pages=f.ocr_pages,
                                   turned_pages=f.turned_pages, document=doc,
                                   text_sha256=_text_sha(doc))
        else:
            todo.append((path, data))
    done = 0
    total = len(todo)
    workers = workers or max(1, min(4, (os.cpu_count() or 2) - 1))
    if todo:
        if workers > 1 and total > 1:
            # fresh interpreters, not forks: a room run reads on a job thread of the API, and a child forked from a
            # multi-threaded process can deadlock on a lock another thread held (Python warns so); the run then waits
            # on that file for ever (CI, 2026-11-27)
            with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
                for room in pool.map(_read_one, [(p, d, use_ocr) for p, d in todo]):
                    cached[room.sha256] = room
                    done += 1
                    if progress:
                        progress(done, total, room.path)
        else:
            for p, d in todo:
                room = _read_one((p, d, use_ocr))
                cached[room.sha256] = room
                done += 1
                if progress:
                    progress(done, total, room.path)
    ordered: list[tuple[str, bytes, RoomFile | None]] = []
    first: set[str] = set()
    for path, data in expanded:
        sha = hashlib.sha256(data).hexdigest()
        ordered.append((path, data, None if sha in first else cached[sha].model_copy(update={"path": path})))
        first.add(sha)
    rooms = unreadable + mark_duplicates(ordered)
    for room in rooms:
        if room.document is not None and room.duplicate_of is None:
            store.put_doc(room.sha256, room.document)
    views = [file_view(r) for r in rooms]
    store.set_files(views)
    return views


def _text_sha(doc) -> str:
    from modeler_intake.room import _normal, document_text

    text = "\n".join(line for _, lines in document_text(doc) for line in lines)
    return hashlib.sha256(_normal(text).encode()).hexdigest()


def import_existing(store: DataRoomStore, *, by: str) -> list[dict]:
    """An existing project's client files (as the Inputs page recorded them) added as the Data room's uploads (plan §4:
    "Open in the Data room" reads their stored files again). A file a zip brought is imported with its zip, not twice;
    the same bytes are one upload. Returns the uploads added."""
    from modeler_project.intake_files import files as recorded

    added = []
    have = {u["sha256"] for u in store.uploads()}
    for record in recorded(store.ws):
        if record.repeat or record.container is not None or record.sha256 in have:
            continue
        path = store.ws.store.blob_path(store.ws.tenant_id, store.ws.project_id, record.sha256)
        if path is None:
            continue
        added.append(store.add_upload(record.name, path.read_bytes(), by=by))
        have.add(record.sha256)
    return added
