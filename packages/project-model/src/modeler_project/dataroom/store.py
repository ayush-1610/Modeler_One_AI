"""The Data room's files of one project, under `<root>/<tenant>/projects/<project>/dataroom/` (plan 2026-11-21 v2 §9).

    uploads.json                 the uploads: name, sha256 (bytes in the project's blobs), who, when
    files.json                   every real file of the uploads, as read (FileView, no document)
    docs/<sha256>.json.gz        each file's read document (SourceDocument), write-once per reader version
    question.json                the question card, and who confirmed it when
    triage/<sha256>.json         the triage agent's answer for one file
    extractions/<sha256>.json    the extractor's answer for one file (tables described, facts quoted), with its model
    reviews/<sha256>.json        the checker's issues with one file's tables, and the extraction they were found in
    writing.json                 the writer's finding lines and request wording (numbers checked against the room)
    decisions.jsonl              the modeler's decisions, append-only: the last line per decision id stands (a subject
                                 excluded by hand is one too, with its period and source: `exclude`)
    entered.jsonl                values entered by a person, append-only, with the reason; a withdrawal is a line too
    requests.jsonl               data request edits (wording, status), append-only
    run.json                     the background run: stage, counts, per-agent model, errors; a pause (why, where, when
                                 it resumes)
    notes/<stage>.json           what a stage's latest run could not do, file by file (triage, extract, check: each
                                 file with no answer, and why)
    publications/<id>.json       what each "Send to the model" rested on, written once (`dataroom.publish`, its shape)
    publications.lock            held while a send is checked and written (`sending`, T70)

Every decision, entered value and confirmation is also written to the project's audit trail (21 CFR Part 11: who, when,
what, why). No path is built from input that is not a checked sha256. Every stored answer is written to a temporary file
and renamed into place (`atomic_write_text`), so a crash while writing leaves the previous answer whole, never half of
the next; the append-only logs skip a line a crash cut short.

The agents' answers are also kept for the whole tenant, by every input that can change them, in
`<root>/<tenant>/dataroom_cache/` (`answer_cache`), so another project's run with the same file, question and model
reuses them.
"""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import json
import re
import threading
from collections import OrderedDict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from modeler_intake.room_specs import Extraction, FileTriage, QuestionCard
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.model import EXCLUDED_BY_HAND, FileView, Value
from modeler_project.workspace import Workspace
from pbpk_domain.atomic_io import atomic_write_bytes, atomic_write_text, file_lock

_SHA = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"[A-Za-z0-9_.:\-\s()/,&+%·]{1,200}")
_PUBLICATION = re.compile(r"pub-\d{8}T\d{6}Z-[0-9a-f]{6}")


DOC_CACHE_BYTES = 256_000_000     # what the documents kept may take (a fixed budget: configuration is read in one place, B5)
MEMORY_PER_JSON_BYTE = 15        # measured 2026-11-29: a 3.8 MB document takes 37 MB in memory, its parts 20 MB more


class DocCache:
    """Read documents kept in memory while their file is unchanged (plan 2026-11-28, phase 1: read once). A room's
    rebuild and every agent stage loaded each document again (decompress and validate) and so worked out its numbered
    parts again (`modeler_intake.room.document_parts` keeps them with the document instance). Keyed by the file's path
    and the sha256 of its bytes (T94: never its inode, time or size, which a rewrite in the same clock tick can keep), so
    a rewritten file is read again; hashing the compressed bytes costs far less than decompressing and validating. Bounded by an estimate of the memory the
    documents take (`DOC_CACHE_BYTES`). A memo of one process, not job state (C8): another process reads the same
    files for itself."""

    def __init__(self, budget: int = DOC_CACHE_BYTES) -> None:
        self.budget = budget
        self.entries: OrderedDict[tuple[str, str], tuple[SourceDocument, int]] = OrderedDict()
        self.weight = 0
        self._lock = threading.Lock()

    def get(self, path: Path) -> SourceDocument | None:
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return None
        key = (str(path), hashlib.sha256(data).hexdigest())
        with self._lock:
            if (hit := self.entries.get(key)) is not None:
                self.entries.move_to_end(key)
                return hit[0]
        raw = gzip.decompress(data)
        doc = SourceDocument.model_validate_json(raw)
        weight = len(raw) * MEMORY_PER_JSON_BYTE
        if weight > self.budget:
            return doc
        with self._lock:
            for old in [k for k in self.entries if k[0] == key[0] and k != key]:     # the file's earlier version
                self.weight -= self.entries.pop(old)[1]
            if key not in self.entries:
                self.entries[key] = (doc, weight)
                self.weight += weight
            while self.weight > self.budget and self.entries:
                self.weight -= self.entries.popitem(last=False)[1][1]
        return doc


_DOCS = DocCache()


def _sha(value: str) -> str:
    if not _SHA.fullmatch(value):
        raise KeyError(f"not a sha256: {value!r}")
    return value


def _block(value: str) -> str:
    if not re.fullmatch(r"[a-z_]{1,40}", value):
        raise KeyError(f"not a building block: {value!r}")
    return value


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


STEP_TEXT_LIMIT = 2000   # characters of a tool's answer the agents' record keeps


class DataRoomStore:
    def __init__(self, ws: Workspace):
        self.ws = ws
        root = getattr(ws.store, "root", None)
        self.available = root is not None
        self.base: Path | None = (Path(root) / ws.tenant_id / "projects" / ws.project_id / "dataroom") if root else None

    def _path(self, *parts: str) -> Path:
        if self.base is None:
            raise RuntimeError("the project store has no file root: the Data room is off")
        return self.base.joinpath(*parts)

    def _read_json(self, *parts: str) -> Any:
        path = self._path(*parts)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def _append(self, name: str, row: dict[str, Any]) -> None:
        path = self._path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with file_lock(path), path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()

    def _rows(self, name: str) -> list[dict[str, Any]]:
        path = self._path(name)
        if not path.exists():
            return []
        return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip().endswith("}")]

    def log_agent_step(self, *, stage: str, file: str, model: str, step: dict[str, Any]) -> None:
        """One turn of an agent (its model's answer, a tool's answer, a switch to another model), append-only: what the
        run's record shows of who said what (21 CFR Part 11 §11.10(e); the governance review, 2026-11-22). A tool's
        long answer (a file's lines) is kept to its first characters: the file itself is the record of its text."""
        def short(value: Any) -> Any:
            if isinstance(value, str) and len(value) > STEP_TEXT_LIMIT:
                return value[:STEP_TEXT_LIMIT] + f" … ({len(value)} characters)"
            return value
        self._append("agent_steps.jsonl", {"at": _now(), "stage": stage, "file": file, "model": model,
                                           **{k: short(v) for k, v in step.items()}})

    def agent_steps(self) -> list[dict[str, Any]]:
        return self._rows("agent_steps.jsonl")

    def record_author(self, *, stage: str, file: str, model: str, identity: str, prompt: str, note: str = "") -> None:
        """Who wrote a saved answer (a stage's, for a file or the delivery), append-only: the model's label, its
        provider/model id, the prompt version, and a note (a checker that was not a second opinion). The evidence report's
        "How this report was made" is read from it (the governance review, 2026-11-22, requirements 8 and 9)."""
        self._append("authors.jsonl", {"at": _now(), "stage": stage, "file": file, "model": model, "identity": identity,
                                       "prompt": prompt, "note": note})

    def authors(self) -> list[dict[str, Any]]:
        return self._rows("authors.jsonl")

    def append_run(self, summary: dict[str, Any]) -> None:
        """A finished run kept beside the live `run.json`, which the next run replaces."""
        self._append("runs.jsonl", summary)

    def runs(self) -> list[dict[str, Any]]:
        return self._rows("runs.jsonl")

    def audit(self, *, actor: str, action: str, resource_id: str, after: dict[str, Any] | None, reason: str | None = None,
              before: dict[str, Any] | None = None) -> None:
        self.ws.store.audit(self.ws.tenant_id).append(actor=actor, action=action, resource_type="dataroom",
                                                      resource_id=f"{self.ws.project_id}/{resource_id}", before=before,
                                                      after=after, reason=reason)

    # --- uploads and files ------------------------------------------------------------------------------------------

    def add_upload(self, name: str, data: bytes, *, by: str) -> dict[str, Any]:
        sha = self.ws.store.put_blob(self.ws.tenant_id, self.ws.project_id, data)
        uploads = self.uploads()
        if not any(u["sha256"] == sha for u in uploads):
            uploads.append({"name": name, "sha256": sha, "size_bytes": len(data), "by": by, "at": _now()})
            atomic_write_text(self._path("uploads.json"), json.dumps(uploads, indent=1, ensure_ascii=False))
            self.audit(actor=by, action="dataroom.upload", resource_id=sha, after={"name": name, "size_bytes": len(data)})
        return next(u for u in uploads if u["sha256"] == sha)

    def uploads(self) -> list[dict[str, Any]]:
        return self._read_json("uploads.json") or []

    def upload_bytes(self, sha256: str) -> bytes:
        path = self.ws.store.blob_path(self.ws.tenant_id, self.ws.project_id, _sha(sha256))
        if path is None:
            raise KeyError(sha256)
        return path.read_bytes()

    def file_bytes(self, sha256: str) -> bytes:
        """A delivered file's bytes (KeyError when no upload holds them): its own upload, else the member of an uploaded
        archive it was unpacked from (`modeler_intake.room.expand_uploads`, as the read stage unpacks them)."""
        from modeler_intake.room import expand_uploads

        wanted = _sha(sha256)
        if any(u["sha256"] == wanted for u in self.uploads()):
            return self.upload_bytes(wanted)
        for u in self.uploads():
            if not u["name"].lower().endswith(".zip"):
                continue
            expanded, _unreadable = expand_uploads([(u["name"], self.upload_bytes(u["sha256"]))])
            for _path, data in expanded:
                if hashlib.sha256(data).hexdigest() == wanted:
                    return data
        raise KeyError(sha256)

    def set_files(self, files: list[FileView]) -> None:
        atomic_write_text(self._path("files.json"), json.dumps([f.model_dump(mode="json") for f in files], indent=1,
                                                               ensure_ascii=False))

    def files(self) -> list[FileView]:
        rows = self._read_json("files.json") or []
        triage = {sha: t for sha in {r["sha256"] for r in rows} if (t := self.triage(sha)) is not None}
        return [FileView.model_validate(r).model_copy(update={"triage": triage.get(r["sha256"])}) for r in rows]

    def put_doc(self, sha256: str, doc: SourceDocument) -> None:
        atomic_write_bytes(self._path("docs", f"{_sha(sha256)}.json.gz"), gzip.compress(doc.model_dump_json(by_alias=True).encode()))

    def doc(self, sha256: str) -> SourceDocument | None:
        return _DOCS.get(self._path("docs", f"{_sha(sha256)}.json.gz"))

    def docs(self) -> dict[str, SourceDocument]:
        return {f.sha256: d for f in self.files() if not f.duplicate_of and (d := self.doc(f.sha256)) is not None}

    # --- the question -------------------------------------------------------------------------------------------------

    def set_question(self, card: QuestionCard, *, by: str, confirmed: bool = False, reason: str = "") -> None:
        atomic_write_text(self._path("question.json"), json.dumps(
            {"card": card.model_dump(mode="json"), "confirmed": confirmed, "by": by, "at": _now()}, indent=1, ensure_ascii=False))
        if confirmed:
            self.audit(actor=by, action="dataroom.question.confirm", resource_id="question",
                       after={"question": card.question, "checklist": [c.id for c in card.checklist]}, reason=reason or None)

    def question(self) -> tuple[QuestionCard | None, bool]:
        row = self._read_json("question.json")
        return (QuestionCard.model_validate(row["card"]), bool(row["confirmed"])) if row else (None, False)

    def question_record(self) -> dict[str, Any]:
        """Who set the question card, and when ({} when there is none)."""
        row = self._read_json("question.json") or {}
        return {k: row[k] for k in ("confirmed", "by", "at") if k in row}

    # --- what each "Send to the model" rested on --------------------------------------------------------------------------

    def put_publication(self, publication_id: str, record: dict[str, Any]) -> None:
        """One publication's record (`dataroom.publish.publication_record`), written once: a second write of the same id
        is refused."""
        if not _PUBLICATION.fullmatch(publication_id):
            raise ValueError("not a publication id")
        path = self._path("publications", f"{publication_id}.json")
        if path.exists():
            raise ValueError(f"publication {publication_id} is already recorded")
        atomic_write_text(path, json.dumps(record, indent=1, ensure_ascii=False, sort_keys=True))

    def sending(self) -> contextlib.AbstractContextManager[None]:
        """Hold the room's send (T70) for the block, across threads and processes (`file_lock` on `publications.lock`,
        which the room's cache does not read): checking whether a press was sent already and sending it are one step, so
        the same press arriving twice at once is still one publication."""
        return file_lock(self._path("publications"))

    def sent(self, intent: str) -> dict[str, Any] | None:
        """The publication that answered the press `intent` (T70), or None when none did."""
        return next((r for r in self.publications() if intent and r.get("intent") == intent), None)

    def publication(self, publication_id: str) -> dict[str, Any] | None:
        return self._read_json("publications", f"{publication_id}.json") if _PUBLICATION.fullmatch(publication_id) else None

    def publications(self) -> list[dict[str, Any]]:
        """Every publication's record, oldest first."""
        folder = self._path("publications")
        if not folder.is_dir():
            return []
        rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("pub-*.json"))
                if _PUBLICATION.fullmatch(p.stem)]
        return sorted(rows, key=lambda r: (str(r.get("at", "")), str(r.get("id", ""))))

    # --- agents' answers ------------------------------------------------------------------------------------------------

    def put_triage(self, triage: FileTriage, sha256: str) -> None:
        atomic_write_text(self._path("triage", f"{_sha(sha256)}.json"), triage.model_dump_json(indent=1))

    def triage(self, sha256: str) -> FileTriage | None:
        row = self._read_json("triage", f"{_sha(sha256)}.json")
        return FileTriage.model_validate(row) if row else None

    def put_extraction(self, extraction: Extraction, sha256: str, *, agent: dict[str, str]) -> None:
        atomic_write_text(self._path("extractions", f"{_sha(sha256)}.json"), json.dumps(
            {"extraction": extraction.model_dump(mode="json"), "agent": agent, "at": _now()}, indent=1, ensure_ascii=False))

    def put_slot_candidates(self, block: str, candidates: list[dict[str, Any]], *, agent: dict[str, str]) -> None:
        """A slot agent's candidates for one building block (T14): proposals for the room's review (T17), never the
        CPF's values. The last run's replace the block's earlier ones."""
        atomic_write_text(self._path("slots", f"{_block(block)}.json"), json.dumps(
            {"block": block, "candidates": candidates, "agent": agent, "at": _now()}, indent=1, ensure_ascii=False))

    def slot_candidates(self, block: str) -> dict[str, Any] | None:
        return self._read_json("slots", f"{_block(block)}.json")

    def put_slot_verdicts(self, block: str, verdicts: list[dict[str, Any]], *, compound: str, candidates_at: str) -> None:
        """The verifier's verdicts on one block's candidates (T15, read by the room's review, T17): `candidates_at` names
        the candidates they checked, so a later agent run leaves them stale instead of shown beside new values."""
        atomic_write_text(self._path("slots", f"{_block(block)}.verdicts.json"), json.dumps(
            {"block": block, "verdicts": verdicts, "compound": compound, "candidates_at": candidates_at, "at": _now()},
            indent=1, ensure_ascii=False))

    def slot_verdicts(self, block: str) -> dict[str, Any] | None:
        return self._read_json("slots", f"{_block(block)}.verdicts.json")

    def extraction(self, sha256: str) -> tuple[Extraction, dict[str, str]] | None:
        row = self._read_json("extractions", f"{_sha(sha256)}.json")
        return (Extraction.model_validate(row["extraction"]), row.get("agent", {})) if row else None

    def extractions(self) -> list[Extraction]:
        return [e for f in self.files() if not f.duplicate_of and (got := self.extraction(f.sha256)) for e in (got[0],)]

    def extraction_stamp(self, sha256: str) -> str:
        """The stored extraction of a file as it now stands (the sha256 of its record; "" when there is none): a review
        names the extraction it checked, so it stands until the extraction is made again."""
        path = self._path("extractions", f"{_sha(sha256)}.json")
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""

    def put_review(self, sha256: str, issues: list[dict[str, Any]], *, agent: str, extraction: str = "") -> None:
        """The checker's issues with one file's tables, and the extraction they were found in (`extraction_stamp`)."""
        atomic_write_text(self._path("reviews", f"{_sha(sha256)}.json"), json.dumps(
            {"issues": issues, "agent": agent, "at": _now(), "extraction": extraction}, indent=1, ensure_ascii=False))

    def review(self, sha256: str) -> dict[str, Any] | None:
        return self._read_json("reviews", f"{_sha(sha256)}.json")

    def review_current(self, sha256: str) -> bool:
        """Whether the file's review checked its extraction as it now stands: a run (or a paused run resumed) does not
        check it again. A review kept before reviews named their extraction is checked once more."""
        row = self.review(sha256)
        return bool(row and row.get("extraction") and row["extraction"] == self.extraction_stamp(sha256))

    def reviews(self) -> dict[str, list[dict[str, Any]]]:
        """The checker's issues per file path."""
        out = {}
        for f in self.files():
            row = self._read_json("reviews", f"{f.sha256}.json") if _SHA.fullmatch(f.sha256) else None
            if row and row.get("issues"):
                out[f.path] = row["issues"]
        return out

    def put_writing(self, findings: dict[str, str], requests: dict[str, str], *, agent: str,
                    basis: dict[str, str] | None = None) -> None:
        """The writer's lines, with code's findings they were written against (`basis`): a line is shown only while code
        still finds the same (assemble's `section`)."""
        atomic_write_text(self._path("writing.json"), json.dumps(
            {"findings": findings, "requests": requests, "basis": basis or {}, "agent": agent, "at": _now()}, indent=1,
            ensure_ascii=False))

    def writing(self) -> dict[str, dict[str, str]]:
        row = self._read_json("writing.json") or {}
        return {"findings": row.get("findings", {}), "requests": row.get("requests", {}), "basis": row.get("basis", {})}

    # --- the modeler's word -------------------------------------------------------------------------------------------------

    def decide(self, decision_id: str, chosen: str, *, by: str, reason: str = "",
               detail: dict[str, str] | None = None) -> dict[str, str]:
        """A choice, with what else it records (`detail`: a hand exclusion's period and source, T68), audited."""
        if not _ID.fullmatch(decision_id) or not _ID.fullmatch(chosen):
            raise ValueError("not a decision id or option id")
        extra = {k: v for k, v in (detail or {}).items() if k not in ("id", "chosen", "reason", "by", "at")}
        row = {"id": decision_id, "chosen": chosen, "reason": reason, "by": by, "at": _now(), **extra}
        self._append("decisions.jsonl", row)
        self.audit(actor=by, action="dataroom.decide", resource_id=decision_id, after={"chosen": chosen, **extra},
                   reason=reason or None)
        return row

    def decisions(self) -> dict[str, dict[str, str]]:
        """The last word per decision id; what a later line does not say again (a hand exclusion's period and source,
        when it is put back) is kept from the line before it."""
        out: dict[str, dict[str, str]] = {}
        for r in self._rows("decisions.jsonl"):
            out[r["id"]] = {**out.get(r["id"], {}), **r}
        return out

    def exclude(self, study: str, subject: str, *, period: str, reason: str, source: str, by: str) -> dict[str, str]:
        """A subject a person leaves out of a study's analysis sets (T68): the room decision `exclusion:<study>:<subject>`
        chosen "out", with the period the reason is about ("" for the whole study), the reason and where it is written.
        Put back by choosing "in" on that decision, with a reason. Both are audited."""
        if not reason.strip() or not source.strip():
            raise ValueError("a subject left out by hand needs the reason and where it is written")
        return self.decide(f"{EXCLUDED_BY_HAND}:{study}:{subject}", "out", by=by, reason=reason.strip(),
                           detail={"period": period.strip(), "source": source.strip()})

    def enter(self, value: Value, *, by: str, reason: str) -> None:
        if not reason.strip():
            raise ValueError("a value entered by a person needs its reason")
        row = value.model_copy(update={"status": "entered", "note": reason}).model_dump(mode="json")
        self._append("entered.jsonl", {"value": row, "by": by, "at": _now()})
        self.audit(actor=by, action="dataroom.enter", resource_id=value.key, after={"value": value.value, "unit": value.unit},
                   reason=reason)

    def withdraw(self, key: str, *, by: str, reason: str) -> None:
        """A person takes back a value they or another person entered (T26): a line of its own, so the entry and its
        withdrawal both stay in the record; the input is then as the files give it. KeyError when no value stands."""
        if not reason.strip():
            raise ValueError("withdrawing an entered value needs its reason")
        stands = next((v for v in self.entered() if v.key == key), None)
        if stands is None:
            raise KeyError(key)
        self._append("entered.jsonl", {"withdrawn": key, "by": by, "reason": reason, "at": _now()})
        self.audit(actor=by, action="dataroom.withdraw", resource_id=key, before={"value": stands.value, "unit": stands.unit},
                   after=None, reason=reason)

    def entered(self) -> list[Value]:
        latest: dict[str, Value] = {}
        for r in self._rows("entered.jsonl"):
            if "withdrawn" in r:
                latest.pop(r["withdrawn"], None)
                continue
            v = Value.model_validate(r["value"])
            latest[v.key] = v
        return list(latest.values())

    def edit_request(self, request_id: str, *, by: str, wording: str | None = None, status: str | None = None) -> None:
        if not re.fullmatch(r"[ABCD]-\d{2}", request_id):
            raise ValueError("not a data request id")
        if status not in (None, "open", "not_needed", "answered"):
            raise ValueError("not a data request status")
        self._append("requests.jsonl", {"id": request_id, "wording": wording, "status": status, "by": by, "at": _now()})
        self.audit(actor=by, action="dataroom.request", resource_id=request_id, after={"status": status, "wording": wording})

    def request_edits(self) -> dict[str, dict[str, str]]:
        out: dict[str, dict[str, str]] = {}
        for r in self._rows("requests.jsonl"):
            entry = out.setdefault(r["id"], {})
            for k in ("wording", "status"):
                if r.get(k) is not None:
                    entry[k] = r[k]
        return out

    # --- the background run -----------------------------------------------------------------------------------------------

    def set_stage_notes(self, stage: str, notes: list[str]) -> None:
        """What a stage could not do, file by file. Not shown with the run yet (each file's turns and errors are in the
        agents' step log, `agent_steps`); the stage's note counts them."""
        if not re.fullmatch(r"[a-z]+", stage):
            raise ValueError("not a stage")
        atomic_write_text(self._path("notes", f"{stage}.json"), json.dumps(notes, indent=1, ensure_ascii=False))

    def stage_notes(self, stage: str) -> list[str]:
        return (self._read_json("notes", f"{stage}.json") or []) if re.fullmatch(r"[a-z]+", stage) else []

    def set_run(self, run: dict[str, Any]) -> None:
        atomic_write_text(self._path("run.json"), json.dumps(run, indent=1, ensure_ascii=False, default=str))

    def run(self) -> dict[str, Any]:
        return self._read_json("run.json") or {"state": "idle"}
