"""T80: re-reading on purpose (spec 2026-12-10 §5.1 and §5.3, plan 2026-12-11 §T80). A newer reader never replaces a
reading by itself: a person has the file read again, sees what changed and accepts it or keeps the old one. A checklist
that gained items is read for those items only, and the project takes that reading at its next send. Scripted fakes
only; no paid model is called."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from modeler_agents.dataroom import checklist_reader, cost, frozen
from modeler_agents.llm import ChatResult, ToolCall
from modeler_api import agent_jobs, dataroom_api, project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import FileProjectStore, Workspace
from modeler_project.dataroom import DataRoomStore, reading_checklists
from modeler_project.dataroom.file_readings import ReadingStore, correction_sha256

pytestmark = pytest.mark.req("T80")
H = {"Authorization": "Bearer t"}
API = "/api/v1/projects/p1/dataroom"
ROOT = Path(__file__).resolve().parents[3]

# typed "other" by code: no checklist, the open pass reads it
NOTES = b"# Notes on EX-02\n\nThe study EX-02 was run in 2020.\nEach subject received 50 mg of Exampleamide.\n" \
        b"The tablet strength is 25 mg.\n"
DOSE = {"field": "study.dose", "subject": "EX-02", "value": "50", "unit": "mg",
        "quote": "Each subject received 50 mg of Exampleamide."}
STRENGTH = {"field": "product.strength", "value": "25", "unit": "mg", "quote": "The tablet strength is 25 mg."}

COA = (b"Certificate of Analysis\nProduct: Exampleamide Tablets 50 mg\nBatch: EX-2401\n"
       b"Manufacturer: Example Pharma, Site North\nAssay: 99.1 % of label claim (limit 95.0-105.0 %)\n")
GAINED = ("product-batch", "assay")       # the items the certificate's checklist gains
ANSWERS = {"product-batch": {"value": "EX-2401", "quote": "Batch: EX-2401"},
           "assay": {"value": "99.1", "unit": "%", "quote": "Assay: 99.1 % of label claim (limit 95.0-105.0 %)"}}


class Reader:
    """A chat model that answers the checklist reader: "other" when asked to type a file, each checklist item from
    `ANSWERS` (any other: not in the file), and the open pass with `facts`. It counts its calls and keeps the ids asked."""

    provider, model = "scripted", "reader-v1"

    def __init__(self) -> None:
        self.calls = 0
        self.ids: set[str] = set()
        self.facts: list[dict[str, Any]] = [DOSE]

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        self.calls += 1
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        if submit == "submit_types":
            answer: dict[str, Any] = {"types": ["other"]}
        elif submit == "submit_open":
            answer = {"facts": self.facts, "tables": []}
        else:
            ids = re.findall(r"(?m)^- ([a-z0-9-]+) \(", messages[1]["content"])
            self.ids |= set(ids)
            answer = {"answers": [{"item": i, "values": [{**ANSWERS[i], "part": "body"}]} if i in ANSWERS
                                  else {"item": i, "not_in_file": True, "searched": ["body"]} for i in ids]}
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{self.calls}", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


class FakeVerifier:
    step_up = True          # the token proves a recent step-up (acr loa2), as signing needs

    def verify(self, token):
        return {"sub": "u1", "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": ["modeler-curator"]},
                "projects": ["*"], "acr": "loa2" if self.step_up else "loa1", "auth_time": int(time.time())}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    store = FileProjectStore(tmp_path)
    reader = Reader()
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    monkeypatch.setattr(agent_jobs, "project_model", lambda agent, ws: (reader if agent == "A8" else None, None))
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    yield TestClient(app), DataRoomStore(Workspace(store, "t1", "p1")), reader
    app.dependency_overrides.clear()


def _wait(c: TestClient) -> dict:
    for _ in range(600):
        run = c.get(f"{API}/run", headers=H).json()["data"]
        if run["state"] != "running":
            assert run["state"] == "done", run
            return run
        time.sleep(0.05)
    raise AssertionError("the run did not finish")


def _run(c: TestClient) -> dict:
    started = c.post(f"{API}/run", headers=H, json={"stages": ["read", "extract"]})
    assert started.status_code == 202, started.text
    return _wait(c)


def _upload(c: TestClient, name: str, data: bytes) -> dict:
    up = c.post(f"{API}/uploads", headers=H, files=[("files", (name, data, "text/plain"))])
    assert up.status_code == 201, up.text
    return _run(c)


def _file(c: TestClient) -> dict:
    got = c.get(f"{API}/readings", headers=H)
    assert got.status_code == 200, got.text
    (one,) = got.json()["data"]["files"]
    return one


def _extraction(room: DataRoomStore, sha: str) -> list[tuple[str, str]]:
    got = room.extraction(sha)
    assert got is not None
    return [(f.field, f.value) for f in got[0].facts]


def _accepted(room: DataRoomStore) -> list[Any]:
    """The acceptances of readings on the tenant's audit chain."""
    return [r.event for r in room.ws.store.audit("t1").records() if r.event.action == "dataroom.reading.accept"]


def _use_checklists(monkeypatch, sets) -> None:
    for module in (reading_checklists, frozen, cost):
        monkeypatch.setattr(module, "checklists", lambda: sets)


def test_reread_is_not_used_until_accepted(setup):
    c, room, reader = setup
    _upload(c, "notes.md", NOTES)
    first = _file(c)
    sha = first["sha256"]
    assert (first["path"], first["reading_id"], first["kind"]) == ("notes.md", "r001", "first")
    assert first["newer_readings"] == [] and first["additive_waiting"] == "" and first["newer_reader"] is False

    reader.facts = [STRENGTH]                       # the file read again gives something else
    started = c.post(f"{API}/readings/{sha}:reread", headers=H)
    assert started.status_code == 202, started.text
    assert started.json()["data"]["state"] == "running"
    run = _wait(c)
    assert "not used until accepted" in {s["id"]: s["note"] for s in run["stages"]}["extract"]

    after = _file(c)
    assert (after["reading_id"], after["kind"]) == ("r001", "first")      # nothing changed by itself
    assert [(n["reading_id"], n["kind"]) for n in after["newer_readings"]] == [("r002", "reread")]
    assert _extraction(room, sha) == [("study.dose", "50")]
    # a run later on still uses the project's reading, and asks nothing
    calls = reader.calls
    _run(c)
    assert reader.calls == calls and _file(c)["reading_id"] == "r001" and _extraction(room, sha) == [("study.dose", "50")]

    # the person sees what changed
    diff = c.get(f"{API}/readings/{sha}/diff", params={"base": "r001", "new": "r002"}, headers=H)
    assert diff.status_code == 200, diff.text
    got = diff.json()["data"]
    assert (got["path"], got["base"], got["new"]) == ("notes.md", "r001", "r002")
    assert [f["fact"]["field"] for f in got["diff"]["added"]] == ["product.strength"]
    assert [f["fact"]["field"] for f in got["diff"]["removed"]] == ["study.dose"]
    assert c.get(f"{API}/readings/{sha}/diff", params={"base": "r001", "new": "r009"}, headers=H).status_code == 404

    # and decides
    assert c.post(f"{API}/readings/{sha}:accept", headers=H, json={"reading_id": "r002", "reason": " "}).status_code == 422
    assert c.post(f"{API}/readings/{sha}:accept", headers=H, json={"reading_id": "r009", "reason": "x"}).status_code == 404
    done = c.post(f"{API}/readings/{sha}:accept", headers=H,
                  json={"reading_id": "r002", "reason": "the re-read gives the strength"})
    assert done.status_code == 200, done.text
    (now,) = done.json()["data"]["files"]
    assert (now["reading_id"], now["kind"], now["newer_readings"]) == ("r002", "reread", [])
    assert _extraction(room, sha) == [("product.strength", "25")]
    # who took it, and why, is on the audit chain
    taken = _accepted(room)[-1]
    assert (taken.actor, taken.reason) == ("u1", "the re-read gives the strength")
    again = c.post(f"{API}/readings/{sha}:accept", headers=H, json={"reading_id": "r002", "reason": "again"})
    assert again.status_code == 409


def test_additive_taken_at_next_send(setup, monkeypatch):
    c, room, reader = setup
    now = reading_checklists.load_checklists()
    coa = now.by_type["certificate_of_analysis"]
    _use_checklists(monkeypatch, now.model_copy(update={"version": "0.1-before", "by_type": {
        **now.by_type, "certificate_of_analysis":
        coa.model_copy(update={"items": tuple(i for i in coa.items if i.id not in GAINED)})}}))
    reader.facts = []
    _upload(c, "coa.txt", COA)
    sha = _file(c)["sha256"]
    card = {"question": "Is the Exampleamide 50 mg test tablet bioequivalent to the reference?"}
    assert c.put(f"{API}/question", headers=H, json={"card": card, "confirmed": True}).status_code == 200
    (apps,) = [d for d in c.get(API, headers=H).json()["data"]["decisions"] if d["id"] == "applications"]
    chosen = c.post(f"{API}/decisions/applications", headers=H, json={"chosen": apps["suggested"] or apps["options"][0]["id"],
                                                                     "reason": "as the question says"})
    assert chosen.status_code == 200, chosen.text

    _use_checklists(monkeypatch, now)               # the set gains two items
    reader.ids.clear()
    _run(c)
    assert reader.ids == set(GAINED)
    waiting = _file(c)
    assert (waiting["reading_id"], waiting["additive_waiting"]) == ("r001", "r002")
    assert ("product.batch", "EX-2401") not in _extraction(room, sha)

    # what the send would do is said before it is signed, and looking writes nothing
    preview = c.get(f"{API}/publication", headers=H).json()["data"]
    assert preview["blocked"] == [], preview
    said = " ".join(preview["notes"])
    assert "coa.txt" in said and "EX-2401" in said and "99.1" in said
    assert _file(c)["reading_id"] == "r001" and ("product.batch", "EX-2401") not in _extraction(room, sha)

    sent = c.post(f"{API}/publish", headers=H, json={"reason": "send with the certificate's batch"})
    assert sent.status_code == 200, sent.text
    assert "EX-2401" in " ".join(sent.json()["data"]["notes"])                # the send's notes list the added facts
    taken = _file(c)
    assert (taken["reading_id"], taken["kind"], taken["additive_waiting"]) == ("r002", "additive", "")
    assert ("product.batch", "EX-2401") in _extraction(room, sha)
    record = room.publication(sent.json()["data"]["publication"])
    assert record is not None and record["basis"]["readings"][sha] == "r002"
    accepted = _accepted(room)[-1]
    assert accepted.actor == "u1" and sent.json()["data"]["publication"] in accepted.reason


def test_parser_change_offers_reread(setup, monkeypatch):
    """Review focus 4: the same bytes parsed otherwise (a new line reader) are another reading. The old one is not read
    onto the new lines, nothing changes by itself, and the room offers the re-read."""
    c, room, reader = setup
    _upload(c, "notes.md", NOTES)
    sha = _file(c)["sha256"]
    before = room.extraction(sha)
    monkeypatch.setattr(checklist_reader, "LINES_VERSION", "999-new-lines")

    offered = _file(c)
    assert offered["newer_reader"] is True
    assert (offered["reading_id"], offered["additive_waiting"], offered["newer_readings"]) == ("r001", "", [])
    calls = reader.calls
    _run(c)
    assert reader.calls == calls and room.extraction(sha) == before and len(ReadingStore(room.ws).readings(sha)) == 1


def test_api_contract():
    """The four routes are in the app and in the committed contract (the whole document is compared by
    `tests/architecture/test_openapi_contract.py`)."""
    base = "/api/v1/projects/{project_id}/dataroom/readings"
    committed = json.loads((ROOT / "docs" / "api" / "openapi.json").read_text(encoding="utf-8"))["paths"]
    served = json.loads(json.dumps(app.openapi()))["paths"]
    for method, path in (("get", base), ("post", base + "/{sha256}:reread"), ("get", base + "/{sha256}/diff"),
                         ("post", base + "/{sha256}:accept")):
        assert method in served.get(path, {}), f"{method.upper()} {path} is not served"
        assert committed.get(path, {}).get(method) == served[path][method], f"{method.upper()} {path} differs"


# --- T81: corrections, appended and signed with the step-up -----------------------------------------------------------

MISREAD = {**DOSE, "subject": "EX-01"}       # the reader put the dose on the wrong study: the file names EX-02


def _correction(room: DataRoomStore, sha: str, subject: str = "EX-02") -> dict[str, Any]:
    """The body that says the file gives the dose for `subject`: the project's reading r001 corrected."""
    (dose,) = ReadingStore(room.ws).get(sha, "r001").facts
    after = dose.model_copy(update={"how": "person", "fact": dose.fact.model_copy(update={"subject": subject})})
    return {"reading_id": "r001", "reason": "the file names the study EX-02",
            "changes": [{"item": "", "before": dose.model_dump(mode="json"), "after": after.model_dump(mode="json")}]}


@pytest.mark.req("T81")
def test_correction_needs_step_up(setup, monkeypatch):
    """A correction is signed with the token's recent step-up, as the send is (`_publish`): 403 STEP_UP_REQUIRED without
    it, and nothing frozen, recorded or signed. With it: one signature covering the correction's record, a new reading the
    project uses, its extraction written from it."""
    c, room, reader = setup
    signed: list[Any] = []
    monkeypatch.setattr(dataroom_api, "record_signature", lambda settings, tenant, signature: signed.append(signature))
    reader.facts = [MISREAD]
    _upload(c, "notes.md", NOTES)
    sha = _file(c)["sha256"]
    readings = ReadingStore(room.ws)
    body = _correction(room, sha)

    monkeypatch.setattr(FakeVerifier, "step_up", False)
    unsigned = c.post(f"{API}/readings/{sha}/corrections", headers=H, json=body)
    assert unsigned.status_code == 403 and unsigned.json()["detail"]["code"] == "STEP_UP_REQUIRED"
    assert (len(readings.readings(sha)), readings.corrections(sha), signed) == (1, [], [])
    assert _file(c)["reading_id"] == "r001"

    monkeypatch.setattr(FakeVerifier, "step_up", True)
    assert c.post(f"{API}/readings/{sha}/corrections", headers=H, json={**body, "reason": " "}).status_code == 422
    done = c.post(f"{API}/readings/{sha}/corrections", headers=H, json=body)
    assert done.status_code == 200, done.text
    data = done.json()["data"]
    (signature,) = signed
    assert (data["reading_id"], data["based_on"], data["signature_id"]) == ("r002", "r001", signature.signature_id)
    assert "Authored" in data["manifestation"] and "Dev User" in data["manifestation"]
    (now,) = data["files"]
    assert (now["reading_id"], now["kind"]) == ("r002", "correction")
    (line,) = readings.corrections(sha)
    assert (line["by"], line["why"], line["signature_id"]) == ("u1", "the file names the study EX-02", signature.signature_id)
    assert signature.record_sha256 == line["record_sha256"] == correction_sha256({k: line[k] for k in (
        "sha256", "based_on", "project", "by", "why", "changes")})
    assert (signature.signer_id, signature.record_type) == ("u1", "dataroom-reading-correction")
    assert signature.record_id == f"p1/dataroom/readings/{sha}/corrections/{line['record_sha256'][:16]}"
    got = room.extraction(sha)
    assert got is not None and [(f.field, f.subject, f.value) for f in got[0].facts] == [("study.dose", "EX-02", "50")]
    assert got[1]["reading"] == "r002"
    corrected = [r.event for r in room.ws.store.audit("t1").records() if r.event.action == "dataroom.reading.correct"]
    assert [(e.actor, e.reason) for e in corrected] == [("u1", "the file names the study EX-02")]

    # the same press again corrects a reading the project no longer uses: refused, nothing signed
    again = c.post(f"{API}/readings/{sha}/corrections", headers=H, json=body)
    assert again.status_code == 409 and len(signed) == 1 and len(readings.corrections(sha)) == 1
    stale = {**body, "reading_id": "r009"}
    assert c.post(f"{API}/readings/{sha}/corrections", headers=H, json=stale).status_code == 404
    # a correction frozen whose signed record is missing is no reading of the file: not compared, not taken
    unsigned = readings.put(readings.get(sha, "r002").model_copy(update={"reading_id": "", "based_on": "r002"}))
    assert c.get(f"{API}/readings/{sha}/diff", params={"base": "r002", "new": unsigned.reading_id}, headers=H).status_code == 404
    assert c.post(f"{API}/readings/{sha}:accept", headers=H,
                  json={"reading_id": unsigned.reading_id, "reason": "take it"}).status_code == 404
    assert _file(c)["newer_readings"] == []


@pytest.mark.req("T81")
def test_correction_follows_d15(setup, monkeypatch):
    """D-15: a file that holds a blinded study's values is not corrected (409 BLINDED, as the T80 routes), judged also on
    the room as the corrected reading would make it, so a correction cannot move a blinded study's value into view.
    Nothing is signed or written."""
    c, room, reader = setup
    signed: list[Any] = []
    monkeypatch.setattr(dataroom_api, "record_signature", lambda settings, tenant, signature: signed.append(signature))
    reader.facts = [MISREAD]
    _upload(c, "notes.md", NOTES)
    sha = _file(c)["sha256"]
    # the rule (faked): a room whose extraction of the file names EX-09 holds a blinded study's values
    real, naming = dataroom_api.room_view, set()

    def room_view(store, replaced=None):
        view = real(store, replaced)
        if any(f.subject == "EX-09" for e in (replaced or {}).values() for f in e.facts):
            naming.add(id(view))
        return view

    monkeypatch.setattr(dataroom_api, "room_view", room_view)
    monkeypatch.setattr(dataroom_api, "blinded_sources", lambda ws: {"EX-09"})
    monkeypatch.setattr(dataroom_api, "withheld_file", lambda view, hidden, s: ("EX-09",) if id(view) in naming else None)
    readings = ReadingStore(room.ws)
    refused = c.post(f"{API}/readings/{sha}/corrections", headers=H, json=_correction(room, sha, subject="EX-09"))
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "BLINDED"
    assert refused.json()["detail"]["blinded_by"] == ["EX-09"]
    # a file withheld as it is now: refused before anything else
    monkeypatch.setattr(dataroom_api, "withheld_file", lambda view, hidden, s: ("EX-09",))
    blinded = c.post(f"{API}/readings/{sha}/corrections", headers=H, json=_correction(room, sha))
    assert blinded.status_code == 409 and blinded.json()["detail"]["code"] == "BLINDED"
    assert (signed, readings.corrections(sha), len(readings.readings(sha))) == ([], [], 1)
    assert readings.used(sha, "p1").reading_id == "r001"


@pytest.mark.req("T81")
def test_corrections_contract():
    path = "/api/v1/projects/{project_id}/dataroom/readings/{sha256}/corrections"
    committed = json.loads((ROOT / "docs" / "api" / "openapi.json").read_text(encoding="utf-8"))["paths"]
    served = json.loads(json.dumps(app.openapi()))["paths"]
    assert "post" in served.get(path, {}), f"POST {path} is not served"
    assert committed.get(path, {}).get("post") == served[path]["post"], f"POST {path} differs"
