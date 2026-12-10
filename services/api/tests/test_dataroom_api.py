"""T-47: the Data room's API (plan 2026-11-21 v2 §5, §9 "API") on a synthetic delivery (the made-up Exampleamide,
`modeler_project.dataroom.synthetic`; never client data): uploads, the background run with agents off, the room, the
modeler's word (question, decision, entered value, request), "Send to the model" signed with the step-up, and the
source viewer's pages and parts. The agents' answers are written straight into the store, as A6-A8 would submit them.
"""

from __future__ import annotations

import hashlib
import json
import time

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from modeler_api import dataroom_api, project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_api.responses import Envelope
from modeler_project import FileProjectStore, Workspace
from modeler_project.dataroom import DataRoomStore, DataRoomView
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import FOLDER, delivery, delivery_zip, seed
from modeler_storage.jobs import FileJobRegistry

pytestmark = pytest.mark.req("T-47")
H = {"Authorization": "Bearer t"}
API = "/api/v1/projects/p1/dataroom"


class FakeVerifier:
    roles: tuple[str, ...] = ("modeler-curator",)
    step_up = True
    sub = "u1"

    def verify(self, token):
        return {"sub": self.sub, "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": list(self.roles)},
                "projects": ["*"], "acr": "loa2" if self.step_up else "loa1", "auth_time": int(time.time())}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    store = FileProjectStore(tmp_path)
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    verifier = FakeVerifier()
    app.dependency_overrides[get_verifier] = lambda: verifier
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    yield TestClient(app), store, verifier
    app.dependency_overrides.clear()


def _run(c: TestClient, **body) -> dict:
    started = c.post(f"{API}/run", headers=H, json=body)
    assert started.status_code == 202, started.text
    assert started.json()["data"]["state"] == "running"
    for _ in range(600):
        run = c.get(f"{API}/run", headers=H).json()["data"]
        if run["state"] != "running":
            return run
        time.sleep(0.1)
    raise AssertionError("the run did not finish")


def _read(c: TestClient) -> dict:
    up = c.post(f"{API}/uploads", headers=H, files=[("files", ("delivery.zip", delivery_zip(), "application/zip"))])
    assert up.status_code == 201, up.text
    return _run(c)


def test_a_delivery_is_uploaded_and_read_with_agents_off_every_agent_stage_saying_why_it_waits(setup):
    c, store, _v = setup
    assert c.get(f"{API}/run", headers=H).json()["data"] == {"state": "idle", "stages": [], "agents": {}, "error": "",
                                                             "started_at": None, "finished_at": None, "pause": None}
    assert c.post(f"{API}/run", headers=H, json={}).status_code == 409          # nothing to read yet
    run = _read(c)
    assert run["state"] == "done" and run["error"] == ""
    stages = {s["id"]: s for s in run["stages"]}
    assert stages["read"]["state"] == "done" and stages["read"]["note"] == "10 files, 0 scanned pages read by OCR"
    for sid in ("question", "triage", "extract", "check", "write"):
        assert stages[sid]["state"] == "skipped" and "no AI model is set up" in stages[sid]["note"]
    again = c.post(f"{API}/uploads", headers=H, files=[("files", ("delivery.zip", delivery_zip(), "application/zip"))])
    assert len(again.json()["data"]["uploads"]) == 1                             # the same bytes are stored once
    room = c.get(API, headers=H).json()["data"]
    assert len(room["files"]) == 10 and room["studies"] == [] and room["question"] is None
    assert [s["id"] for s in room["sections"]][:3] == ["files", "requirements", "substance"]
    assert room["requirements"] is None                                           # no question card yet
    assert next(s for s in room["sections"] if s["id"] == "files")["finding"] == "10 files read"
    # one run at a time: a run held anywhere refuses a second start
    lease = FileJobRegistry(store.root).claim("t1", "p1", "dataroom")
    try:
        assert c.post(f"{API}/run", headers=H, json={}).status_code == 409
    finally:
        FileJobRegistry(store.root).release(lease)
    assert c.post(f"{API}/run", headers=H, json={"stages": ["read", "nothing"]}).status_code == 422
    # a run left "running" by a job that is gone (a restart) reads as failed, with why
    DataRoomStore(Workspace(store, "t1", "p1")).set_run({"state": "running", "stages": [{"id": "read", "state": "running"}]})
    stopped = c.get(f"{API}/run", headers=H).json()["data"]
    assert stopped["state"] == "failed" and "restarted" in stopped["error"] and stopped["stages"][0]["state"] == "failed"


def test_the_room_is_assembled_from_the_agents_answers_and_the_modelers_word_is_audited(setup):
    c, store, _v = setup
    _read(c)
    ws = Workspace(store, "t1", "p1")
    seed(DataRoomStore(ws))
    room = c.get(API, headers=H).json()["data"]
    (study,) = room["studies"]
    sets = {s["name"]: len(s["subjects"]) for s in study["sets"]}
    assert (sets["dosed"], sets["completed"], sets["modeling"], sets["auc"]) == (8, 7, 6, 5)
    assert "LLOQ" in study["excluded"]["3"] and study["nca_method_client"] == "linear trapezoidal"
    assert {d["medium"] for d in room["dissolution"]} == {"pH 6.8 phosphate buffer", "pH 1.2 HCl"}
    assert all(d["weibull_curve"] for d in room["dissolution"])
    assert next(v for v in room["substance"] if v["key"].startswith("substance.mw"))["status"] == "verified"
    # the room is kept until a file it is made from changes
    assert dataroom_api.room_of(DataRoomStore(ws)) is dataroom_api.room_of(DataRoomStore(ws))

    # the question card, confirmed: its checklist's missing item becomes a data request
    card = room["question"]
    assert not room["question_confirmed"]
    confirmed = c.put(f"{API}/question", headers=H, json={"card": card, "confirmed": True, "reason": "as drafted"})
    assert confirmed.status_code == 200 and confirmed.json()["data"]["question_confirmed"]
    assert any("Particle size" in r["title"] for r in confirmed.json()["data"]["requests"])

    # a decision: an option it does not offer is refused, another than the suggestion needs a reason
    decision = "population:EX-01"
    assert c.post(f"{API}/decisions/{decision}", headers=H, json={"chosen": "Martian_2099"}).status_code == 400
    assert c.post(f"{API}/decisions/{decision}", headers=H, json={"chosen": "European_ICRP_2002"}).status_code == 422
    assert c.post(f"{API}/decisions/nothing:here", headers=H, json={"chosen": "x"}).status_code == 404
    chosen = c.post(f"{API}/decisions/{decision}", headers=H, json={"chosen": "European_ICRP_2002", "reason": "sensitivity run"})
    assert chosen.status_code == 200, chosen.text
    made = next(d for d in chosen.json()["data"]["decisions"] if d["id"] == decision)
    assert (made["chosen"], made["by"], made["reason"]) == ("European_ICRP_2002", "Dev User", "sensitivity run")
    # a decision whose id holds a slash and spaces (a product's name) is reached by its encoded path
    release = next(d for d in made and chosen.json()["data"]["decisions"] if d["id"].startswith("release:Refamide"))
    path = release["id"].replace(" ", "%20")
    assert c.post(f"{API}/decisions/{path}", headers=H, json={"chosen": release["suggested"]}).status_code == 200

    # a value entered by a person fills the missing input and closes its request
    logp = next(r for r in chosen.json()["data"]["requests"] if r["input"] == "phys.logp")
    assert c.post(f"{API}/entered", headers=H, json={"key": "phys.logp", "label": "Lipophilicity", "value": 2.4,
                                                     "unit": "Log Units", "reason": ""}).status_code == 422
    entered = c.post(f"{API}/entered", headers=H, json={"key": "phys.logp", "label": "Lipophilicity", "value": 2.4,
                                                        "unit": "Log Units", "reason": "the client's e-mail of 2026-11-20"})
    room = entered.json()["data"]
    row = next(r for r in room["inputs"] if r["name"] == "phys.logp")
    assert (row["value"], row["status"], row["note"]) == (2.4, "entered", "the client's e-mail of 2026-11-20")
    assert not any(r["title"] == logp["title"] for r in room["requests"])
    # and the person can withdraw it again (T26): audited as theirs, the input missing and asked for again
    assert c.post(f"{API}/entered/withdraw", headers=H, json={"key": "phys.logp", "reason": ""}).status_code == 422
    assert c.post(f"{API}/entered/withdraw", headers=H, json={"key": "phys.mw", "reason": "a typing error"}).status_code == 404
    withdrawn = c.post(f"{API}/entered/withdraw", headers=H, json={"key": "phys.logp", "reason": "a typing error"})
    assert withdrawn.status_code == 200, withdrawn.text
    row = next(r for r in withdrawn.json()["data"]["inputs"] if r["name"] == "phys.logp")
    assert row["status"] == "missing" and any(r["input"] == "phys.logp" for r in withdrawn.json()["data"]["requests"])
    gone = [r.event for r in store.audit("t1").records() if r.event.action == "dataroom.withdraw"]
    assert len(gone) == 1 and gone[0].actor == "u1" and gone[0].reason == "a typing error"
    room = c.post(f"{API}/entered", headers=H, json={"key": "phys.logp", "label": "Lipophilicity", "value": 2.4,
                                                     "unit": "Log Units", "reason": "the client's e-mail of 2026-11-20"}).json()["data"]

    # a data request's wording and status
    request = room["requests"][0]["id"]
    edited = c.patch(f"{API}/requests/{request}", headers=H, json={"wording": "Please send the actual sampling times.",
                                                                    "status": "not_needed"})
    got = next(r for r in edited.json()["data"]["requests"] if r["id"] == request)
    assert (got["wording"], got["status"]) == ("Please send the actual sampling times.", "not_needed")
    assert c.patch(f"{API}/requests/Z-99", headers=H, json={"status": "open"}).status_code == 404
    assert c.patch(f"{API}/requests/{request}", headers=H, json={}).status_code == 422

    actions = [r.event.action for r in store.audit("t1").records() if r.event.resource_type == "dataroom"]
    for action in ("dataroom.upload", "dataroom.run", "dataroom.question.confirm", "dataroom.decide", "dataroom.enter",
                   "dataroom.request"):
        assert action in actions



def test_a_subject_is_left_out_by_hand_and_put_back_each_audited_in_the_persons_name(setup):
    """T68: a person leaves a subject out of a study's analysis sets by hand, with the period, the reason and where it is
    written, and puts it back through its decision with a reason; a study, subject or period the room does not have is
    refused, and so is an exclusion without its reason or source."""
    c, store, _v = setup
    _read(c)
    seed(DataRoomStore(Workspace(store, "t1", "p1")))
    (study,) = c.get(API, headers=H).json()["data"]["studies"]
    assert "2" in next(s["subjects"] for s in study["sets"] if s["name"] == "modeling")
    url = f"{API}/studies/EX-01/exclusions"
    body = {"subject": "02", "period": "2", "reason": "vomited 1 h after the dose", "source": "EX-01 synopsis.pdf, line 8"}
    assert c.post(f"{API}/studies/EX-99/exclusions", headers=H, json=body).status_code == 404
    assert c.post(url, headers=H, json={**body, "subject": "99"}).status_code == 422
    assert c.post(url, headers=H, json={**body, "period": "7"}).status_code == 422
    assert c.post(url, headers=H, json={**body, "reason": " "}).status_code == 422
    assert c.post(url, headers=H, json={**body, "source": ""}).status_code == 422
    out = c.post(url, headers=H, json=body)
    assert out.status_code == 200, out.text
    room = out.json()["data"]
    (study,) = room["studies"]
    assert "2" not in next(s["subjects"] for s in study["sets"] if s["name"] == "modeling")
    assert study["excluded"]["2"] == "excluded by hand: vomited 1 h after the dose (period 2; written in EX-01 synopsis.pdf, line 8)"
    made = next(d for d in room["decisions"] if d["id"] == "exclusion:EX-01:2")
    assert (made["chosen"], made["reason"], made["by"]) == ("out", "vomited 1 h after the dose", "Dev User")
    # put back through its decision, and left out again there: each with a reason
    assert c.post(f"{API}/decisions/exclusion:EX-01:2", headers=H, json={"chosen": "in"}).status_code == 422
    assert c.post(f"{API}/decisions/exclusion:EX-01:2", headers=H, json={"chosen": "out"}).status_code == 422
    back = c.post(f"{API}/decisions/exclusion:EX-01:2", headers=H, json={"chosen": "in", "reason": "misread"})
    assert back.status_code == 200, back.text
    (study,) = back.json()["data"]["studies"]
    assert "2" in next(s["subjects"] for s in study["sets"] if s["name"] == "modeling") and "2" not in study["excluded"]
    events = [r.event for r in store.audit("t1").records() if r.event.resource_id == "p1/exclusion:EX-01:2"]
    assert [(e.actor, e.action, e.after, e.reason) for e in events] == [
        ("u1", "dataroom.decide", {"chosen": "out", "period": "2", "source": "EX-01 synopsis.pdf, line 8"},
         "vomited 1 h after the dose"),
        ("u1", "dataroom.decide", {"chosen": "in"}, "misread")]

def test_send_to_the_model_waits_on_the_decisions_then_is_signed_once_with_the_step_up(setup, monkeypatch):
    c, store, verifier = setup
    signed = []
    monkeypatch.setattr(dataroom_api, "record_signature", lambda settings, tenant, signature: signed.append(signature))
    _read(c)
    room_store = DataRoomStore(Workspace(store, "t1", "p1"))
    seed(room_store, confirmed=True)
    plan = c.get(f"{API}/publication", headers=H).json()["data"]
    assert plan["blocked"] and plan["blocked"][0].startswith("decisions waiting") and plan["evidence"]
    refused = c.post(f"{API}/publish", headers=H, json={"reason": "inputs confirmed"})
    assert refused.status_code == 409 and refused.json()["detail"]["blocked"] == plan["blocked"]
    for d in c.get(API, headers=H).json()["data"]["decisions"]:
        room_store.decide(d["id"], d["suggested"], by="u1", reason="as suggested")
    plan = c.get(f"{API}/publication", headers=H).json()["data"]
    assert plan["blocked"] == [] and len(plan["datasets"]) == 2
    assert {"target": "phys.mw", "value": "412.5 g/mol"} in plan["evidence"]
    verifier.step_up = False
    unsigned = c.post(f"{API}/publish", headers=H, json={"reason": "inputs confirmed"})
    assert unsigned.status_code == 403 and unsigned.json()["detail"]["code"] == "STEP_UP_REQUIRED"
    verifier.step_up = True
    sent = c.post(f"{API}/publish", headers=H, json={"reason": "inputs confirmed"})
    assert sent.status_code == 200, sent.text
    data = sent.json()["data"]
    assert (data["evidence"], data["datasets"], data["skipped"], data["superseded"]) == (len(plan["evidence"]), 2, 0, 0)
    assert "Reviewed" in data["manifestation"] and data["signature_id"]
    # what is sent otherwise than the files suggest is said before and after: the releases a Weibull curve does not
    # describe (the SME decides). The study is fasted at dosing; its meals at 4 h and 10 h after the dose are every arm's
    assert plan["notes"] == data["notes"] and not any("meal" in n for n in plan["notes"])
    assert any("LOT-X levels off at 87 %" in n and "the SME decides" in n for n in plan["notes"])
    # what the send rested on, kept for the plan and the MAP: its sha256 is in what the signature covers
    record = room_store.publication(data["publication"])
    assert record is not None and record["id"] == data["publication"] and record["signature_id"] == data["signature_id"]
    basis = record["basis"]
    assert record["basis_sha256"] == data["basis_sha256"] == hashlib.sha256(json.dumps(
        basis, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    signed_record = json.dumps({"evidence": [e["id"] for e in record["evidence"]], "datasets": [d["id"] for d in record["datasets"]],
                                "publication": record["id"], "basis_sha256": record["basis_sha256"]}, sort_keys=True)
    (signature,) = signed
    assert signature.record_sha256 == record["signed_record_sha256"] == hashlib.sha256(signed_record.encode()).hexdigest()
    assert signature.record_id == f"p1/dataroom/publication/{record['id']}"
    assert basis["question"]["confirmed"] and basis["question"]["card"]["question"].startswith("Does the reformulated")
    apps = basis["applications"]
    assert apps["by_person"] and apps["by"] == "u1" and apps["chosen"] == ("+".join(apps["ids"]) or "none")
    assert basis["question"]["confirmed_by"] == "e2e-fixture" and basis["question"]["confirmed_at"]
    assert {d["id"] for d in basis["decisions"]} >= {"analysis-set:EX-01", "population:EX-01", "meal:EX-01"}
    assert all(d["reason"] == "as suggested" and d["by"] == "u1" for d in basis["decisions"])
    room = c.get(API, headers=H).json()["data"]
    assert [r["id"] for r in basis["open_requests"]] == [r["id"] for r in room["requests"] if r["status"] == "open"]
    assert basis["blq"] == [{"study_id": "EX-01", "lloq": 0.5, "unit": "ng/mL", "analysis_set": "modeling",
                             "arithmetic_mean": "below the LLOQ counted as 0",
                             "geometric_mean": "below the LLOQ left out (quantifiable values only)"}]
    assert basis["notes"] == plan["notes"] and {d["food_state"] for d in record["datasets"]} == {"fasted"}
    assert [[(m["time_h"], m["template"]) for m in d["meals"]] for d in record["datasets"]] == [
        [(4.0, "Meal: Standard (Human)"), (10.0, "Meal: Standard (Human)")]] * 2
    assert len(basis["nca_reproduction"]) == 1 and isinstance(basis["nca_differ"], list)
    again = c.post(f"{API}/publish", headers=H, json={"reason": "again"}).json()["data"]
    assert (again["evidence"], again["datasets"], again["skipped"], again["superseded"]) == (0, 0, len(plan["evidence"]) + 2, 0)
    assert again["publication"] != data["publication"] and len(room_store.publications()) == 2
    publishes = [r.event for r in store.audit("t1").records() if r.event.action == "dataroom.publish"]
    assert publishes[-1].resource_id == f"p1/publication/{again['publication']}"
    assert publishes[0].after["basis_sha256"] == data["basis_sha256"]


def _ready_to_send(c, store, monkeypatch):
    monkeypatch.setattr(dataroom_api, "record_signature", lambda settings, tenant, signature: None)
    _read(c)
    room_store = DataRoomStore(Workspace(store, "t1", "p1"))
    seed(room_store, confirmed=True)
    for d in c.get(API, headers=H).json()["data"]["decisions"]:
        room_store.decide(d["id"], d["suggested"], by="u1", reason="as suggested")
    return room_store


def test_one_press_sent_three_times_is_one_publication_signed_once(setup, monkeypatch):
    """T70 (T66 R-22): one press of "Send to the model" reached the API three times within one step-up and made three
    signed publications. The press's intent makes a request sent again (the step-up's retry, a browser's resend of a
    request whose answer was lost) the same send: answered with the first publication, nothing written or signed again,
    even once the room has changed since (the first send blinded a study). A new press is a new send."""
    c, store, verifier = setup
    signed = []
    room_store = _ready_to_send(c, store, monkeypatch)
    monkeypatch.setattr(dataroom_api, "record_signature", lambda settings, tenant, signature: signed.append(signature))
    press = {"reason": "inputs confirmed", "intent": "press-6f1c2a9e4b7d"}
    answers = [c.post(f"{API}/publish", headers=H, json=press) for _ in range(3)]
    assert [a.status_code for a in answers] == [200, 200, 200], answers[-1].text
    first, *again = [a.json()["data"] for a in answers]
    assert len(room_store.publications()) == 1 and len(signed) == 1
    assert all(a["publication"] == first["publication"] and a["signature_id"] == first["signature_id"] for a in again)
    assert [a["repeated"] for a in (first, *again)] == [False, True, True]
    assert all((a["evidence"], a["datasets"], a["manifestation"]) == (first["evidence"], first["datasets"],
                                                                         first["manifestation"]) for a in again)
    publishes = [r.event for r in store.audit("t1").records() if r.event.action == "dataroom.publish"]
    assert len(publishes) == 1
    # the room reads who sent it and when: the send card says "Sent by … at …"
    last = c.get(f"{API}/publication", headers=H).json()["data"]["last"]
    assert last["publication"] == first["publication"] and last["by"] == "Dev User" and last["at"]
    assert (last["evidence"], last["datasets"]) == (first["evidence"], first["datasets"])
    # a new press is a new send, signed again; another person's intent is not theirs to repeat
    second = c.post(f"{API}/publish", headers=H, json={"reason": "sent again", "intent": "press-0a1b2c3d4e5f"})
    assert second.status_code == 200 and second.json()["data"]["repeated"] is False
    assert len(room_store.publications()) == 2 and len(signed) == 2
    verifier.sub = "u2"
    stolen = c.post(f"{API}/publish", headers=H, json=press)
    assert stolen.status_code == 409 and len(room_store.publications()) == 2 and len(signed) == 2
    assert c.post(f"{API}/publish", headers=H, json={"reason": "x", "intent": "../../etc"}).status_code == 422


def test_presses_sent_at_once_are_signed_once(setup, monkeypatch):
    """The same press arriving twice at the same moment (two threads) still makes one publication: the check for an
    earlier send of the press and the send itself are one step per project."""
    import threading

    c, store, _v = setup
    signed = []
    room_store = _ready_to_send(c, store, monkeypatch)
    monkeypatch.setattr(dataroom_api, "record_signature", lambda settings, tenant, signature: signed.append(signature))
    press = {"reason": "inputs confirmed", "intent": "press-1234567890ab"}
    codes: list[int] = []
    threads = [threading.Thread(target=lambda: codes.append(c.post(f"{API}/publish", headers=H, json=press).status_code))
               for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codes == [200, 200] and len(room_store.publications()) == 1 and len(signed) == 1


def test_a_redraft_failure_after_the_send_is_stored_answers_200_with_the_fill_from_data_room_hint(setup, monkeypatch, caplog):
    c, store, _v = setup
    room_store = _ready_to_send(c, store, monkeypatch)

    def boom(*_a, **_k):
        raise RuntimeError("redraft exploded")

    monkeypatch.setattr("modeler_project.brief_from_room.draft_brief_from_room", boom)
    sent = c.post(f"{API}/publish", headers=H, json={"reason": "inputs confirmed"})
    assert sent.status_code == 200, sent.text
    data = sent.json()["data"]
    # UX-25: the note names the room's button, where it is now (Start's page leads to the room)
    assert any("Fill from the Data room" in n and "Question and Context of Use" in n for n in data["notes"]) and data["signature_id"]
    assert room_store.publication(data["publication"]) is not None and len(room_store.publications()) == 1
    assert "redraft exploded" in caplog.text


def test_a_redraft_that_saved_part_of_the_brief_then_failed_still_answers_200(setup, monkeypatch):
    from modeler_project import brief_from_room

    c, store, _v = setup
    room_store = _ready_to_send(c, store, monkeypatch)

    def half(*_a, **_k):
        raise RuntimeError("failed after the first save")

    monkeypatch.setattr(brief_from_room, "save_brief", half)
    sent = c.post(f"{API}/publish", headers=H, json={"reason": "inputs confirmed"})
    assert sent.status_code == 200, sent.text
    assert len(room_store.publications()) == 1


def test_an_inputs_refresh_failure_after_the_send_is_stored_answers_200_with_a_note(setup, monkeypatch, caplog):
    c, store, _v = setup
    room_store = _ready_to_send(c, store, monkeypatch)

    def boom(*_a, **_k):
        raise RuntimeError("refresh exploded")

    monkeypatch.setattr(dataroom_api, "refresh_inputs", boom)
    sent = c.post(f"{API}/publish", headers=H, json={"reason": "inputs confirmed"})
    assert sent.status_code == 200, sent.text
    assert dataroom_api.REFRESH_FAILED_NOTE in sent.json()["data"]["notes"]
    assert len(room_store.publications()) == 1 and "refresh exploded" in caplog.text


def test_a_failure_before_the_send_is_stored_still_answers_an_error(setup, monkeypatch):
    c, store, _v = setup
    room_store = _ready_to_send(c, store, monkeypatch)

    def refuse(*_a, **_k):
        raise ValueError("cannot write")

    monkeypatch.setattr(dataroom_api, "publish", refuse)
    sent = c.post(f"{API}/publish", headers=H, json={"reason": "inputs confirmed"})
    assert sent.status_code == 409 and room_store.publications() == []


def test_the_source_viewer_draws_a_page_as_it_was_read_and_numbers_a_sheets_lines(setup):
    c, _store, _v = setup
    _read(c)
    files = {f["path"]: f for f in c.get(API, headers=H).json()["data"]["files"]}
    pdf = files[f"{FOLDER}/Clinical/EX-01 synopsis.pdf"]
    info = c.get(f"{API}/files/{pdf['sha256']}", headers=H).json()["data"]
    assert info["pages"] == [{"page": 1, "width": 612.0, "height": 792.0}] and info["parts"] == []
    page = c.get(f"{API}/files/{pdf['sha256']}/pages/1.png?scale=1", headers=H)
    assert page.status_code == 200 and page.headers["content-type"] == "image/png" and page.content[:4] == b"\x89PNG"
    assert int.from_bytes(page.content[16:20], "big") == 612
    assert c.get(f"{API}/files/{pdf['sha256']}/pages/2.png", headers=H).status_code == 404
    lines = c.get(f"{API}/files/{pdf['sha256']}/parts/p1", headers=H).json()["data"]["lines"]
    assert lines[2]["cells"][0]["text"].startswith("Treatments: A = Refamide") and lines[2]["cells"][0]["box"]
    sheet = files[f"{FOLDER}/In vitro/Solubility.tsv"]
    info = c.get(f"{API}/files/{sheet['sha256']}", headers=H).json()["data"]
    assert info["pages"] == [] and info["parts"] == ["sheet:Solubility"]
    assert c.get(f"{API}/files/{sheet['sha256']}/pages/1.png", headers=H).status_code == 404
    part = c.get(f"{API}/files/{sheet['sha256']}/parts/sheet:Solubility", headers=H).json()["data"]
    assert [c["text"] for c in part["lines"][1]["cells"]] == ["Water", "6.5", "0.21"]
    assert part["lines"][1]["cells"][2]["ref"] == "C2"
    assert c.get(f"{API}/files/{'0' * 64}", headers=H).status_code == 404
    assert c.get(f"{API}/files/{sheet['sha256']}/parts/sheet:Nothing", headers=H).status_code == 404
    assert len(delivery()) == 10


def test_an_existing_projects_client_files_open_in_the_data_room_once(setup):
    c, store, _v = setup
    from modeler_project.intake_files import open_delivery, record_arrival

    ws = Workspace(store, "t1", "p1")
    opened = open_delivery(ws, by="u1")
    files = delivery()
    for path in (f"{FOLDER}/In vitro/Solubility.tsv", f"{FOLDER}/Literature/Label.md"):
        record_arrival(ws, files[path], path.rsplit("/", 1)[-1], delivery=opened, by="u1")
    first = c.post(f"{API}/import-existing", headers=H).json()["data"]
    assert [u["name"] for u in first["added"]] == ["Solubility.tsv", "Label.md"] and len(first["uploads"]) == 2
    again = c.post(f"{API}/import-existing", headers=H).json()["data"]
    assert again["added"] == [] and len(again["uploads"]) == 2
    assert _run(c)["stages"][0]["note"] == "2 files, 0 scanned pages read by OCR"


def test_a_reader_reads_the_room_and_changes_nothing(setup):
    c, _store, verifier = setup
    verifier.roles = ("modeler-viewer",)
    assert c.get(API, headers=H).status_code == 200
    up = c.post(f"{API}/uploads", headers=H, files=[("files", ("delivery.zip", delivery_zip(), "application/zip"))])
    assert up.status_code == 403
    assert c.post(f"{API}/run", headers=H, json={}).status_code == 403


def test_every_dataroom_route_is_typed():
    # the router is not in the locked list of guarded routers ([response] in boundaries.toml); it is held to the same rule
    for route in dataroom_api.router.routes:
        assert isinstance(route, APIRoute)
        model = route.response_model
        assert route.path.endswith(".png") or (model is not None and hasattr(model, "model_fields")), route.path


@pytest.mark.req("T-41", "T-47", "T-50")
def test_settle_is_typed_and_guarded(setup, monkeypatch):
    # P6 (the note 2026-11-30 §6): a click on a Needs you item; a Writer's, no step-up (an audited click, not a signature)
    c, store, verifier = setup
    (route,) = [r for r in dataroom_api.router.routes if isinstance(r, APIRoute) and r.path.endswith("/settle")]
    assert route.path == "/api/v1/projects/{project_id}/dataroom/settle" and route.methods == {"POST"}
    assert route.response_model is Envelope[DataRoomView]
    room = DataRoomStore(Workspace(store, "t1", "p1"))
    room.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(room, use_ocr=False, workers=1)
    seed(room, confirmed=True)
    body = {"decision": "applications", "take": "apply", "path": "", "seen": "0" * 64, "value": "APP-12 food effect"}
    assert c.post(f"{API}/settle", headers=H, json={**body, "decision": "meal:EX-01"}).status_code == 404   # not projected
    assert c.post(f"{API}/settle", headers=H, json={**body, "decision": "food:EX-99"}).status_code == 404   # not in the room
    for wrong in ({"seen": "x"}, {"take": "both"}, {"decision": ""}, {"extra": 1}, {"value": "x" * 2001}):
        assert c.post(f"{API}/settle", headers=H, json={**body, **wrong}).status_code == 422, wrong
    asked = {k: v for k, v in body.items() if k != "value"}
    assert c.post(f"{API}/settle", headers=H, json=asked).status_code == 422     # the value the click asks for is required
    # no brief (`seed` writes none), so nothing was shown or settled to the value asked for (the owner, 2026-12-04):
    # changed since it was shown. The 200 of an item settled to that value is test_room_decisions_api.py's
    refused = c.post(f"{API}/settle", headers=H, json=body)
    assert refused.status_code == 409 and refused.json()["detail"] == "changed since it was shown: look again", refused.text

    def elsewhere(*args, **kwargs):
        raise ValueError("not a decision id or option id")
    monkeypatch.setattr(dataroom_api, "settle", elsewhere)     # only a refused click is a 409
    assert TestClient(app, raise_server_exceptions=False).post(f"{API}/settle", headers=H, json=body).status_code == 500
    verifier.roles = ("modeler-viewer",)
    assert c.post(f"{API}/settle", headers=H, json=body).status_code == 403
