"""The Data room (plan 2026-11-21 v2): from any client delivery to an evidence report and traced PK-Sim inputs.

The agents describe (tables, quoted facts); code reads, checks and computes (`extract`, `clinical`, `invitro`,
`assemble`); the modeler decides (`store.decide`). `room_view` gives the whole room as the page and the report show it.
"""

from __future__ import annotations

from collections.abc import Mapping

from modeler_intake.room_specs import Extraction
from modeler_project.dataroom.assemble import Inputs, assemble
from modeler_project.dataroom.dosecard import SlotMw
from modeler_project.dataroom.model import DataRoomView, MadeBy
from modeler_project.dataroom.store import DataRoomStore


def room_inputs(store: DataRoomStore, replaced: Mapping[str, Extraction] | None = None) -> Inputs:
    """What the room is assembled from, read from the store: only the documents an extraction points into are loaded.
    `replaced` (sha256 → extraction): the room as it would be with these in place of the stored ones (a reading not
    taken yet, T80); nothing is written."""
    question, confirmed = store.question()
    files = store.files()
    extractions = store.extractions() if not replaced else [
        e for f in files if not f.duplicate_of
        and (e := replaced.get(f.sha256) or ((got := store.extraction(f.sha256)) and got[0]))]
    wanted = {t.file or e.file for e in extractions for t in e.tables} | {f.file or e.file for e in extractions for f in e.facts}
    by_path = {f.path: f.sha256 for f in files}
    docs = {sha: d for path in wanted if (sha := by_path.get(path)) and (d := store.doc(sha)) is not None}
    # a file with a page read by OCR, or not read, is graded (R2) even when no agent's answer points into it
    scans = {f.sha256: d for f in files if not f.duplicate_of and f.sha256 not in docs and (f.ocr_pages or f.state != "read")
             and (d := store.doc(f.sha256)) is not None}
    return Inputs(files=files, docs=docs, question=question, question_confirmed=confirmed, extractions=extractions,
                  decisions=store.decisions(), entered=store.entered(), request_edits=store.request_edits(),
                  reviews=store.reviews(), writing=store.writing(), scans=scans, slot_mw=slot_mw(store))


def slot_mw(store: DataRoomStore) -> SlotMw | None:
    """The free base's molecular weight a person accepted in the slot review (T17), the value the CPF will hold (a slot
    choice stands over the room's at the send), for the dose card (T69); None when none stands or it is not in g/mol.
    Its file is the dose's source too, so a send that withholds that file (D-15) does not send the dose worked from it."""
    from modeler_project import evidence_register
    from modeler_project.dataroom.model import Chip
    from modeler_project.dataroom.slot_review import EVIDENCE_PREFIX
    from modeler_project.evidence import EvidenceState
    from pbpk_domain import parameters

    standing = [i for i in evidence_register.items(store.ws)
                if i.id.startswith(EVIDENCE_PREFIX) and i.state is EvidenceState.ACCEPTED
                and parameters.canonical(i.target) == "phys.mw" and isinstance(i.value, int | float) and i.value > 0
                and (i.unit or "").replace(" ", "").lower() in ("g/mol", "da")]
    if not standing:
        return None
    item = max(standing, key=lambda i: i.decided_at.isoformat() if i.decided_at else "")
    src = item.source
    file = next((f for f in store.files() if src.doc_sha256 and f.sha256 == src.doc_sha256), None)
    chip = Chip(file=file.path, sha256=file.sha256, part=f"p{src.page}" if src.page else "body", line=1,
                text=item.quote) if file is not None else None
    return SlotMw(value=float(item.value), by=item.decided_by or "", source=chip)


def room_view(store: DataRoomStore, replaced: Mapping[str, Extraction] | None = None) -> DataRoomView:
    """The room assembled from the store (`replaced`: with these extractions in place of the stored ones,
    `room_inputs`)."""
    view = assemble(room_inputs(store, replaced))
    made = made_by(store.authors(), store.agent_steps())
    return view.model_copy(update={"made_by": made, "made_summary": made_summary(made)})


STAGE_WORDS = {"question": "the question card", "triage": "sorting", "extract": "reading", "check": "checking",
               "write": "the findings"}


def _service(identity: str) -> str:
    from modeler_project.data_permissions import CLOUD_SERVICES, IN_HOUSE

    provider = identity.split("/", 1)[0]
    return "our server" if provider in IN_HOUSE else CLOUD_SERVICES.get(provider, provider or "unknown")


# a switch's kind (`modeler_agents.llm.failure_kind`) in the report's words
SWITCH_WORDS = {"timeout": "no answer in time", "connect": "its service could not be reached",
                "daily": "a daily limit spent", "key": "its key was refused",
                "model": "its provider does not serve the model", "quota": "the account's spend limit was reached",
                "request": "its provider refused the request as it is set up", "refusal": "the model declined the request",
                "context": "the request was too long for it", "server": "its service did not answer"}


def made_by(authors: list[dict], steps: list[dict]) -> tuple[MadeBy, ...]:
    """Who wrote each stage's latest answer for each file, with the models that could not answer before it."""
    switches: dict[tuple[str, str], list[str]] = {}
    for s in steps:
        if s.get("type") == "model_switch":
            why = str(s.get("why", ""))
            # a model the provider does not serve, or a key it refuses, is said as what it is (the audit, 2026-11-28:
            # a 404 that moved the chain on read "its service did not answer" in the report's provenance). The switch's
            # kind first (plan 2026-11-28-one-journey P21: a 400 read "its key was refused"); the words for older records.
            short = SWITCH_WORDS.get(str(s.get("kind", ""))) or (
                "no answer in time" if "no answer within" in why else "a daily limit spent" if "daily" in why
                else "resting after a failure" if "resting" in why else "a second opinion" if "second opinion" in why
                else "its provider does not serve the model" if "does not serve" in why
                else "its key was refused" if any(w in why for w in ("rejected the key", "refused the key",
                                                                      "refused the credentials"))
                else "its service did not answer")
            switches.setdefault((s.get("stage", ""), s.get("file", "")), []).append(f"{s.get('from')} → {s.get('to')} ({short})")
    latest: dict[tuple[str, str], dict] = {}
    for a in authors:
        latest[(a["stage"], a["file"])] = a
    order = list(STAGE_WORDS)
    return tuple(MadeBy(stage=a["stage"], file=a["file"], model=a["model"], service=_service(a.get("identity", "")),
                        prompt=a.get("prompt", ""), at=a.get("at", ""), note=a.get("note", ""),
                        switches=tuple(dict.fromkeys(switches.get((a["stage"], a["file"]), []))))
                 for a in sorted(latest.values(), key=lambda a: (order.index(a["stage"]) if a["stage"] in order else 9,
                                                                  a["file"])))


def made_summary(made: tuple[MadeBy, ...]) -> str:
    """One sentence for the report: which models read the files, where they ran, and that code checked every value."""
    reading = [m for m in made if m.stage == "extract"]
    if not made:
        return ""
    counts: dict[tuple[str, str], int] = {}
    for m in reading or made:
        counts[(m.model, m.service)] = counts.get((m.model, m.service), 0) + 1
    unit = "file" if reading else "step"
    parts = [f"{model} on {service} for {n} {unit}{'s' if n != 1 else ''}" for (model, service), n in counts.items()]
    switched = sum(1 for m in made if m.switches)
    return ("Models: " + "; ".join(parts) + (f" ({switched} after another model could not answer)" if switched else "")
            + ". Code read and checked every value; a modeler confirms each.")


__all__ = ["DataRoomStore", "DataRoomView", "Inputs", "assemble", "made_by", "made_summary", "room_inputs", "room_view",
           "slot_mw"]
