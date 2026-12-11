"""T-41: P0 initiate and the P1 brief through the API, with the agent scripted and PubChem stubbed."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from modeler_agents.llm import ChatResult, ToolCall
from modeler_api import brief_api, jobs, project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import FileProjectStore
from modeler_project.identity import IdentityError

pytestmark = pytest.mark.req("T-41")
H = {"Authorization": "Bearer t"}
PROPOSAL = (b"PBPK model of exampleamide.\nObjective: predict exposure after a single oral dose of 50 mg in healthy adults.\n"
            b"The client will provide the clinical PK data of study EX-101.")


class FakeVerifier:
    def verify(self, token):
        return {"sub": "u1", "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": ["modeler-curator"]},
                "projects": ["*"], "acr": "loa2", "auth_time": int(time.time())}


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = FileProjectStore(tmp_path)
    monkeypatch.setenv("MODELER_READ_ROOT", str(tmp_path))
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    from modeler_api.config import reload_settings

    reload_settings()
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    yield TestClient(app), store
    app.dependency_overrides.clear()
    reload_settings()


def _initiate(c) -> str:
    response = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false",
                                                                     "context": "Generic IR tablet project for a US client."},
                      files=[("files", ("proposal.txt", PROPOSAL, "text/plain"))])
    assert response.status_code == 201, response.text
    return response.json()["data"]["project_id"]


def test_a_new_project_never_takes_an_existing_projects_id(client, monkeypatch):
    """A second project of one name gets a random 4-character suffix. One already taken is drawn again: reusing it would
    overwrite that project and open its Data room, client files and all, as the new one's."""
    c, _ = client
    draws = iter(["aaaa", "aaaa", "bbbb"])
    monkeypatch.setattr(brief_api, "uuid", SimpleNamespace(uuid4=lambda: SimpleNamespace(hex=next(draws))))
    assert _initiate(c) == "exampleamide-pbpk"
    other = _initiate(c)
    assert other == "exampleamide-pbpk-aaaa"
    sent = c.post(f"/api/v1/projects/{other}/dataroom/uploads", headers=H, files=[("files", ("a.txt", b"x", "text/plain"))])
    assert sent.status_code == 201, sent.text
    new = _initiate(c)
    assert new == "exampleamide-pbpk-bbbb"
    assert c.get(f"/api/v1/projects/{new}/dataroom/uploads", headers=H).json()["data"]["uploads"] == []


def test_initiate_creates_project_documents_and_a_first_brief(client):
    c, _ = client
    pid = _initiate(c)
    assert pid == "exampleamide-pbpk"
    docs = c.get(f"/api/v1/projects/{pid}/documents", headers=H).json()["data"]["documents"]
    assert sorted(d["role"] for d in docs) == ["context", "proposal"]
    proposal = next(d for d in docs if d["role"] == "proposal")
    page = c.get(f"/api/v1/projects/{pid}/documents/{proposal['sha256']}/pages/1", headers=H).json()["data"]
    assert "single oral dose of 50 mg" in page["text"]
    raw = c.get(f"/api/v1/projects/{pid}/documents/{proposal['sha256']}/raw", headers=H)
    assert raw.content == PROPOSAL
    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    assert view["brief"]["fields"]["drug.name"]["value"] == "Exampleamide"
    assert view["agents"]["enabled"] is False and view["blocking"] > 0
    project = c.get(f"/api/v1/projects/{pid}", headers=H)
    assert project.status_code == 200 and project.json()["data"]["compounds"] == ["Exampleamide"]


def test_unsupported_upload_is_refused(client):
    c, _ = client
    r = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "X", "extract": "false"},
               files=[("files", ("scan.gif", b"GIF89a", "image/gif"))])
    assert r.status_code == 422 and "unsupported" in r.json()["detail"]


def test_extraction_with_a_scripted_agent_then_edit_and_preview(client):
    c, store = client
    pid = _initiate(c)
    sha = next(d["sha256"] for d in c.get(f"/api/v1/projects/{pid}/documents", headers=H).json()["data"]["documents"]
               if d["role"] == "proposal")

    class Scripted:
        provider, model = "test", "scripted"

        def __init__(self):
            self.turns = [[("propose_field", {"path": "scenarios[0].dose", "value": "50", "unit": "mg",
                                              "quote": "single oral dose of 50 mg", "doc_sha256": sha, "page": 1})], []]

        def complete(self, messages, tools):
            calls = self.turns.pop(0) if self.turns else []   # the focused passes find nothing more
            return ChatResult(content="done", finish_reason="", model="s", usage={"input_tokens": 1, "output_tokens": 1},
                              tool_calls=tuple(ToolCall(id="c", name=n, arguments=a) for n, a in calls))

    def no_pubchem(name):
        raise IdentityError("PubChem is not reachable from this host")

    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=Scripted(), fetch_identity=no_pubchem)
    assert result["status"] == "COMPLETED" and result["accepted"] == 1 and result["brief_version"] == 2
    run = c.get(f"/api/v1/projects/{pid}/agent-runs/{result['run_id']}", headers=H).json()["data"]
    assert run["run"]["status"] == "COMPLETED" and any(s["kind"] == "tool_result" for s in run["steps"])

    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    dose = view["brief"]["groups"]["scenarios"][0]["dose"]
    assert dose["status"] == "EXTRACTED" and dose["citations"][0]["quote"] == "single oral dose of 50 mg"

    edit = {"changes": [{"path": "scenarios[0].dose", "status": "EDITED", "value": 100, "note": "amendment 1"}],
            "reason": "client amended the dose"}
    preview = c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={**edit, "preview": True}).json()["data"]["impact"]
    assert any(ch["path"].endswith("dose.value") for ch in preview["changes"])
    v2 = c.get(f"/api/v1/projects/{pid}/artifacts/brief/main", headers=H).json()["data"]
    assert v2["version"] == 2 and v2["created_by"] == f"agent:{result['run_id']}"
    assert v2["reason"].startswith("extracted by A1 (1 field accepted, 0 rejected)")    # a run that ended as it should (P22)
    saved = c.put(f"/api/v1/projects/{pid}/brief", headers=H, json=edit).json()["data"]
    assert saved["artifact"]["version"] == 3 and saved["artifact"]["reason"] == "client amended the dose"

    # nothing is approved (D-27): the brief's approval is gone, the one review is the MAP signature
    assert c.post(f"/api/v1/projects/{pid}/brief:approve", headers=H, json={}).status_code == 404

    bad = c.put(f"/api/v1/projects/{pid}/brief", headers=H,
                json={"changes": [{"path": "drug.modality", "status": "EDITED", "value": "pill", "note": "x"}], "reason": "r"})
    assert bad.status_code == 422 and "not one of" in bad.json()["detail"]


def test_an_intake_stopped_by_a_refused_key_keeps_its_failures_kind_for_start(client):
    """P21 (the audit's LLM-03): Start guessed why A1 stopped from the error's words, and the Claude API's "refused the
    key (401)" matched none of them ("the AI model stopped with an error"). A1's run record keeps the kind
    (`summary.failure`), which Start maps to Admin → Keys."""
    from modeler_agents.run import LLMUnavailableError

    c, store = client
    pid = _initiate(c)

    class KeyRefused:
        provider, model = "anthropic", "claude-sonnet-5-5"

        def complete(self, messages, tools):
            raise LLMUnavailableError("The Claude API refused the key (401): check the key in the admin console (Keys)",
                                      kind="key")

    def no_pubchem(name):
        raise IdentityError("PubChem is not reachable from this host")

    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=KeyRefused(), fetch_identity=no_pubchem)
    assert result["status"] == "LLM_UNAVAILABLE"
    last = next(r for r in c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]["runs"]
                if r["agent"] == "A1-proposal-intake")
    assert last["summary"]["failure"] == "key" and "refused the key (401)" in last["summary"]["error"]


def _a1_trail(c, pid: str, version: int) -> tuple[dict, dict, int]:
    """The brief's version, its audit event and the turns Agent activity counts for the project's latest A1 run."""
    brief = c.get(f"/api/v1/projects/{pid}/artifacts/brief/main", headers=H).json()["data"]
    assert brief["version"] == version
    events = c.get(f"/api/v1/projects/{pid}/audit", headers=H).json()["data"]["events"]
    revise = next(e for e in events if e["action"] == "artifact.revise" and e["resource_type"] == "brief"
                  and e["resource_id"] == f"{pid}/main@v{version}")
    runs = c.get(f"/api/v1/projects/{pid}/agent-runs", headers=H).json()["data"]["runs"]
    return brief, revise, next(r for r in runs if r["agent"] == "A1-proposal-intake")["turns"]


def test_a_failed_a1_run_names_its_failure_in_the_brief_version_and_the_audit_trail(client):
    """P22 (the audit's J-11): an A1 run refused at its first call wrote the brief's next version as "extracted by A1 (0
    fields accepted, 0 rejected)", by the run, while the run's record said LLM_UNAVAILABLE after 0 turns. The version's
    reason now says what the run did; a version A1 gave no field to is the system's, and its reason names the run."""
    from modeler_agents.run import LLMUnavailableError

    c, store = client
    pid = _initiate(c)
    plan_before = c.get(f"/api/v1/projects/{pid}/artifacts/requirements/main", headers=H).json()["data"]["version"]

    class KeyRefused:
        provider, model = "test", "refused"

        def complete(self, messages, tools):
            raise LLMUnavailableError("the provider refused the key (401): check the key in the admin console (Keys)",
                                      kind="key")

    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=KeyRefused(), fetch_identity=_no_pubchem)
    assert result["status"] == "LLM_UNAVAILABLE" and result["accepted"] == 0
    assert result["brief_version"] == 2 and result["drafted_by_code"] > 0       # code drafted from the proposal
    brief, revise, turns = _a1_trail(c, pid, 2)
    run = result["run_id"]
    assert turns == 0
    assert brief["reason"] == (f"A1 run {run} failed after 0 turns: its key was refused (key); nothing from A1; "
                               f"{result['drafted_by_code']} drafted by code")
    assert brief["created_by"] == "system"                                       # not agent:<run>: A1 gave it nothing
    assert (revise["actor"], revise["reason"]) == ("system", brief["reason"])
    plan = c.get(f"/api/v1/projects/{pid}/artifacts/requirements/main", headers=H).json()["data"]
    assert plan["version"] == plan_before + 1 and plan["created_by"] == "system"  # the data plan derived from it


class _ReadsTheDose:
    """A1's model: it proposes the proposal's dose, then lists the documents every turn (`lost`: no answer after)."""

    provider, model = "test", "scripted"

    def __init__(self, sha: str, lost: bool = False):
        self.sha, self.lost, self.calls = sha, lost, 0

    def complete(self, messages, tools):
        from modeler_agents.run import LLMUnavailableError

        self.calls += 1
        if self.calls > 1 and self.lost:
            raise LLMUnavailableError("no answer within 600 s", kind="timeout")
        name, args = ("propose_field", {"path": "scenarios[0].dose", "value": "50", "unit": "mg", "doc_sha256": self.sha,
                                        "quote": "single oral dose of 50 mg", "page": 1}) if self.calls == 1 \
            else ("list_documents", {})
        return ChatResult(content="", finish_reason="", model="s", usage={"input_tokens": 1, "output_tokens": 1},
                          tool_calls=(ToolCall(id=f"c{self.calls}", name=name, arguments=args),))


def _proposal_sha(c, pid: str) -> str:
    return next(d["sha256"] for d in c.get(f"/api/v1/projects/{pid}/documents", headers=H).json()["data"]["documents"]
                if d["role"] == "proposal")


def test_an_a1_read_cut_short_by_its_turn_limit_reads_in_part_and_stays_the_author_of_what_it_gave(client):
    """P22 (the audit's J-11): a general read that reached its turn limit is "read in part", in its own words, with the
    run's turns in all; the version A1 gave a field to stays the run's."""
    c, store = client
    pid = _initiate(c)
    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=_ReadsTheDose(_proposal_sha(c, pid)),
                                      fetch_identity=_no_pubchem, max_turns=2)
    assert result["status"] == "INCOMPLETE" and result["accepted"] == 1
    brief, revise, turns = _a1_trail(c, pid, 2)
    assert turns > 2                                        # the general read's 2, then the short passes on what it left
    assert brief["reason"].startswith("read in part by A1: its general read stopped before it finished (stopped after 2 "
                                      f"turns); {turns} turns in all, 1 field accepted, 0 rejected")
    assert brief["created_by"] == revise["actor"] == f"agent:{result['run_id']}" and revise["reason"] == brief["reason"]


def test_an_a1_read_stopped_for_repeating_itself_says_so_not_that_it_reached_its_turn_limit(client):
    """P22's review: a general read the loop stopped because the model repeated the same calls (`llm.REPEAT_LIMIT`)
    read "reached its turn limit (31 turns; …)" with a limit of 80, 31 being the whole run's turns. The reason now gives
    the read's own words, and the turns as the run's in all."""
    from modeler_agents.llm import REPEAT_LIMIT

    c, store = client
    pid = _initiate(c)
    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=_ReadsTheDose(_proposal_sha(c, pid)),
                                      fetch_identity=_no_pubchem)
    assert result["status"] == "INCOMPLETE" and result["accepted"] == 1
    brief, revise, turns = _a1_trail(c, pid, 2)
    assert 2 + REPEAT_LIMIT < turns < 80                    # stopped long before its limit; the short passes ran after
    assert brief["reason"].startswith(
        "read in part by A1: its general read stopped before it finished (stopped: it repeated the same calls with the "
        f"same answers {REPEAT_LIMIT} turns in a row); {turns} turns in all, 1 field accepted, 0 rejected")
    assert "turn limit" not in brief["reason"] and "stopped after" not in brief["reason"]
    assert brief["created_by"] == revise["actor"] == f"agent:{result['run_id']}" and revise["reason"] == brief["reason"]


def test_an_a1_run_that_raised_a_question_then_failed_is_the_author_of_the_question(client):
    """P22's review: a run that raised a question (`mark_missing`) and then lost its model read "nothing from A1", by
    `system`, while the version held the question with A1 as its author. The question counts as what A1 gave."""
    from modeler_agents.run import LLMUnavailableError

    class AsksThenLost:
        provider, model = "test", "scripted"

        def __init__(self):
            self.calls = 0

        def complete(self, messages, tools):
            self.calls += 1
            if self.calls > 1:
                raise LLMUnavailableError("no answer within 600 s", kind="timeout")
            return ChatResult(content="", finish_reason="", model="s", usage={"input_tokens": 1, "output_tokens": 1},
                              tool_calls=(ToolCall(id="c1", name="mark_missing", arguments={
                                  "path": "drug.salt_form", "question": "Which salt form is given?"}),))

    c, store = client
    pid = _initiate(c)
    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=AsksThenLost(), fetch_identity=_no_pubchem)
    assert result["status"] == "LLM_UNAVAILABLE" and result["accepted"] == 0
    brief, revise, turns = _a1_trail(c, pid, 2)
    run = f"agent:{result['run_id']}"
    assert turns == 1 and [(q["field"], q["raised_by"]) for q in brief["content"]["questions"]
                           if q["raised_by"] == run] == [("drug.salt_form", run)]
    assert brief["reason"].startswith("A1 failed after 1 turn: no answer in time (timeout); 0 fields accepted, 0 "
                                      "rejected, 1 question raised before it stopped")
    assert brief["created_by"] == revise["actor"] == run and revise["reason"] == brief["reason"]


def test_an_a1_model_lost_after_one_field_names_the_failure_and_the_counts(client):
    """P22 (the audit's J-11): a model lost after one accepted field names both the failure and what A1 gave."""
    c, store = client
    pid = _initiate(c)
    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=_ReadsTheDose(_proposal_sha(c, pid), lost=True),
                                      fetch_identity=_no_pubchem)
    assert result["status"] == "LLM_UNAVAILABLE" and result["accepted"] == 1
    brief, revise, turns = _a1_trail(c, pid, 2)
    assert turns == 1
    assert brief["reason"].startswith("A1 failed after 1 turn: no answer in time (timeout); 1 field accepted, 0 rejected "
                                      "before it stopped")
    assert brief["created_by"] == revise["actor"] == f"agent:{result['run_id']}" and revise["reason"] == brief["reason"]


@pytest.mark.parametrize(("status", "accepted", "said"), [
    ("COMPLETED", 1, "extracted by A1 (1 field accepted, 0 rejected)"),
    ("COMPLETED", 2, "extracted by A1 (2 fields accepted, 0 rejected)"),
    ("LLM_UNAVAILABLE", 1, ("A1 failed after 1 turn: no answer in time (timeout); 1 field accepted, 0 rejected before "
                            "it stopped")),
])
def test_the_a1_reason_counts_one_field_as_one_field(status, accepted, said):
    """P22's third review: the counts said "1 fields accepted", where its turns and questions were singular for one."""
    assert brief_api._a1_reason(status, "timeout", "", 1, accepted, 0, 0) == said


def test_a_field_a_person_set_while_a1_read_is_not_counted_as_a1s_in_the_version(client):
    """P22's second review: who the version is by was decided from A1's outcome, before the merge skips the fields a
    person set meanwhile, so a version holding no field and no question of A1's read "extracted by A1 (1 fields accepted,
    0 rejected)", by `agent:<run>`. It is now decided from the version as merged."""
    c, store = client
    pid = _initiate(c)
    model = _ReadsTheDose(_proposal_sha(c, pid))
    turn = model.complete

    def edits_on_the_second_turn(messages, tools):
        if model.calls == 1:                    # A1 proposed the dose; the person edits it before A1 is done
            edit = {"changes": [{"path": "scenarios[0].dose", "status": "EDITED", "value": 100, "note": "amendment"}],
                    "reason": "client amended the dose"}
            assert c.put(f"/api/v1/projects/{pid}/brief", headers=H, json=edit).status_code == 200
        return turn(messages, tools)

    model.complete = edits_on_the_second_turn  # type: ignore[method-assign]
    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=model, fetch_identity=_no_pubchem, max_turns=3)
    assert result["accepted"] == 1 and result["brief_version"] == 3          # v2: the person's edit
    brief, revise, turns = _a1_trail(c, pid, 3)
    run = result["run_id"]
    dose = brief["content"]["groups"]["scenarios"][0]["dose"]
    assert (dose["value"], dose["status"], dose["by"]) == (100.0, "EDITED", "u1")
    assert not [q for q in brief["content"]["questions"] if q["raised_by"] == f"agent:{run}"]
    assert brief["created_by"] == revise["actor"] == "system" and revise["reason"] == brief["reason"]
    assert brief["reason"].startswith(f"read in part by A1 run {run}: its general read stopped before it finished "
                                      f"(stopped after 3 turns); {turns} turns in all, 1 field accepted, 0 rejected; 1 "
                                      "of the accepted not kept: a person changed it during the run")


@pytest.mark.req("T-50")
def test_the_agents_m15_draft_waits_on_a_person_who_confirms_it_in_place(client):
    # page review 1 (the owner's decisions 1b and 4 of 2026-10-29): suggested ratings and why, never a value until confirmed
    c, store = client
    pid = _initiate(c)
    sha = next(d["sha256"] for d in c.get(f"/api/v1/projects/{pid}/documents", headers=H).json()["data"]["documents"]
               if d["role"] == "proposal")
    why = {"how_the_model_is_used": "The exposure prediction supports dose selection alongside the clinical data",
           "what_a_wrong_decision_means": "A wrong exposure estimate could expose patients to too high a dose",
           # the ratings differ: why the stricter tier fits (the owner, 2026-11-06)
           "why_this_tier": "Too high a dose would harm patients, so the stricter risk, high, is the one to meet"}

    class Scripted:
        provider, model = "test", "scripted"

        def __init__(self):
            self.turns = [[("propose_field", {"path": "qoi.text", "value": "exposure after a single 50 mg oral dose",
                                              "quote": "predict exposure after a single oral dose of 50 mg", "doc_sha256": sha,
                                              "page": 1}),
                           ("propose_field", {"path": "qoi.context_of_use", "value": "healthy adults",
                                              "quote": "50 mg in healthy adults", "doc_sha256": sha, "page": 1})],
                          [("draft_risk_assessment", {"influence": "medium", "consequence": "high", **why})], []]

        def complete(self, messages, tools):
            calls = self.turns.pop(0) if self.turns else []   # the focused passes find nothing more
            return ChatResult(content="done", finish_reason="", model="s", usage={"input_tokens": 1, "output_tokens": 1},
                              tool_calls=tuple(ToolCall(id="c", name=n, arguments=a) for n, a in calls))

    def no_pubchem(name):
        raise IdentityError("PubChem is not reachable from this host")

    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=Scripted(), fetch_identity=no_pubchem)
    assert result["status"] == "COMPLETED" and result["accepted"] == 7
    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    fields = view["brief"]["fields"]
    assert fields["m15.influence_suggested"]["status"] == "DRAFTED" and fields["m15.influence_suggested"]["value"] == "medium"
    assert fields["m15.influence"]["value"] == why["how_the_model_is_used"]
    assert fields["m15.influence_rating"]["status"] == "MISSING"           # the rating itself waits on the person
    assert fields["m15.risk_justification"]["status"] == "DRAFTED"
    assert fields["m15.risk_justification"]["value"] == why["why_this_tier"]
    assert view["start"]["risk"]["target_default"] == 10.0                  # offered, not set (the owner, 2026-11-06)
    assert fields["acceptance.internal_target_pe"]["status"] == "MISSING"
    issues = [(i["path"], i["message"]) for i in view["start"]["issues"]]
    assert ("m15.influence", "How the model is used: confirm the draft, or change it") in issues
    assert ("acceptance.tier", "Model influence: not rated yet") in issues   # the rating itself waits on the person
    confirmed = c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={"changes": [
        {"path": "m15.influence", "status": "CONFIRMED"},
        {"path": "m15.consequence", "status": "EDITED", "value": "Too high a dose could harm patients"},
        {"path": "m15.risk_justification", "status": "CONFIRMED"}]})
    assert confirmed.status_code == 200, confirmed.text
    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    assert {"m15.influence", "m15.consequence"}.isdisjoint(i["path"] for i in view["start"]["issues"])
    for path in ("m15.influence", "m15.risk_justification"):
        assert view["brief"]["fields"][path]["status"] == "CONFIRMED" and view["brief"]["fields"][path]["by"] == "u1"
    # the person rates (the owner, 2026-11-02): influence differs from the suggestion and waits until it settles on one
    rated = c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={"changes": [
        {"path": "m15.influence_rating", "status": "EDITED", "value": "high"},
        {"path": "m15.consequence_rating", "status": "EDITED", "value": "high"},
        {"path": "acceptance.tier", "status": "EDITED", "value": "high"}]})
    assert rated.status_code == 200, rated.text
    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    assert view["start"]["risk"]["disagreements"] == [
        {"dimension": "influence", "rating": "high", "suggested": "medium", "settled": False, "reason": ""}]
    assert any(i["path"] == "m15.influence_differs" for i in view["start"]["issues"])
    kept = c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={"changes": [
        {"path": "m15.influence_differs", "status": "EDITED", "value": "the model alone sets the dose"}]})
    assert kept.status_code == 200, kept.text
    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    assert view["start"]["risk"]["disagreements"][0]["settled"] is True
    assert all(i["path"] != "m15.influence_differs" for i in view["start"]["issues"])


@pytest.mark.req("T-50")
def test_start_edits_ask_no_reason_refuse_a_risk_outside_its_m15_range_and_keep_the_checklist_current(client):
    """Redesign §3.1: the checklist exists from the start and follows each saved brief; D-28 gates and the ICH M15 risk
    are in the brief's answer; a tier its two ratings do not admit is refused."""
    c, _store = client
    pid = _initiate(c)
    checklist = c.get(f"/api/v1/projects/{pid}/requirements", headers=H)
    assert checklist.status_code == 200 and checklist.json()["data"]["artifact"]["status"] != "STALE"
    first = checklist.json()["data"]["artifact"]["version"]
    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    assert view["catalog"]["short_brief"][0] == "drug.name" and view["catalog"]["short_group_fields"]["scenarios"]
    assert {g["gate"]: g["state"] for g in view["start"]["gates"]}["pbpk_model"] == "not_set"
    assert "Model risk: not set yet (it is never assumed)" in view["start"]["problems"]
    assert "CYP3A4" in view["start"]["pathway_suggestions"]
    # page review 1: each issue names its field; the tier's criteria and loosest target; what each application adds
    issues = {i["path"]: i["message"] for i in view["start"]["issues"]}
    assert issues["acceptance.tier"] == "Model risk: not set yet (it is never assumed)"
    assert [i["message"] for i in view["start"]["issues"]] == view["start"]["problems"]
    risk = view["start"]["risk"]
    assert risk["criteria"]["medium"] == ("AUC within 1.5-fold and Cmax within 1.5-fold, in 80% of studies; "
                                          "and |prediction error| < 10 % for AUC and Cmax of every study")
    assert risk["target_max"]["medium"] == 33.3 and risk["ruleset"].endswith("(UNVERIFIED)")
    food = next(a for a in view["start"]["applications"] if a["code"] == "APP-12")
    assert food["name"] == "food effect" and "FaSSIF / FeSSIF solubility" in food["adds"]
    assert view["start"]["pathways_not_named"] == []

    def put(*changes, reason=""):
        return c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={
            "changes": [{"path": p, "status": "EDITED", "value": v} for p, v in changes], **({"reason": reason} if reason else {})})

    rated = put(("m15.influence_rating", "high"), ("m15.consequence_rating", "high"))
    assert rated.status_code == 200, rated.text
    data = rated.json()["data"]
    assert data["artifact"]["reason"] == "edited: m15.influence_rating, m15.consequence_rating"
    assert data["start"]["risk"]["allowed"] == ["high"]
    refused = put(("acceptance.tier", "low"))
    assert refused.status_code == 422 and "admits a model risk of high, not low" in refused.json()["detail"]
    saved = put(("acceptance.tier", "high"), ("scope.pbpk_model", "minimal"), ("scenarios[0].route", "oral")).json()["data"]
    assert not saved["start"]["risk"]["problems"]
    assert "PBPK model: minimal PBPK: not supported yet" in saved["start"]["problems"]
    after = c.get(f"/api/v1/projects/{pid}/requirements", headers=H).json()["data"]
    assert after["artifact"]["version"] > first and after["artifact"]["status"] != "STALE"
    assert any(line["status"] == "NOT_SUPPORTED" and line["needed_because"] == "scope.pbpk_model"
               for line in after["feasibility"]["lines"])


@pytest.mark.req("T-42")
def test_the_data_plan_follows_every_brief_change_and_keeps_a_persons_override_with_no_approval(client):
    c, _ = client
    pid = _initiate(c)
    changes = [{"path": path, "status": "EDITED", "value": value} for path, value in (
        ("drug.modality", "small_molecule"), ("qoi.applications", ["APP-01"]), ("scenarios[0].route", "oral"),
        ("data_plan[0].item", "clinical PK of EX-101"), ("data_plan[0].category", "clinical_pk_oral"),
        ("data_plan[0].provider", "CLIENT"))]
    assert c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={"changes": changes}).status_code == 200
    plan = c.get(f"/api/v1/projects/{pid}/requirements", headers=H).json()["data"]
    assert plan["artifact"]["status"] == "DRAFT" and plan["counts"]["applicable"] > 10      # current, never approved
    po = next(i for i in plan["matrix"]["items"] if i["req_id"] == "REQ-obs.po_fasted_range")
    assert po["provider"] == "CLIENT" and po["provider_statement"] == "clinical PK of EX-101"

    changed = c.put(f"/api/v1/projects/{pid}/requirements/REQ-phys.logp", headers=H,
                    json={"provider": "CLIENT", "reason": "the client measured logD7.4"}).json()["data"]
    logp = next(i for i in changed["matrix"]["items"] if i["req_id"] == "REQ-phys.logp")
    assert logp["provider"] == "CLIENT" and logp["provider_source"] == "override"
    c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={"changes": [
        {"path": "drug.bcs_class", "status": "EDITED", "value": "II"}]})
    kept = c.get(f"/api/v1/projects/{pid}/requirements", headers=H).json()["data"]
    assert kept["artifact"]["version"] > changed["artifact"]["version"]                      # re-derived from the edit
    assert next(i for i in kept["matrix"]["items"] if i["req_id"] == "REQ-phys.logp")["provider_source"] == "override"
    assert c.post(f"/api/v1/projects/{pid}/requirements:approve", headers=H, json={}).status_code == 404


def test_one_upload_carries_the_proposal_and_the_clients_files(client):
    """Map rows p0-files and p3-upload: the client's files go straight to Inputs; one that cannot be read is reported
    with the reason, and the project still starts."""
    from modeler_intake.client_template import build_template

    c, _ = client
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    answer = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false"},
                    files=[("files", ("proposal.txt", PROPOSAL, "text/plain")),
                           ("client_files", ("ModelerOne_ClientData.xlsx", build_template(), xlsx)),
                           ("client_files", ("scan.gif", b"GIF89a", "image/gif"))])
    assert answer.status_code == 201, answer.text
    started = answer.json()["data"]
    assert [d["role"] for d in started["documents"]] == ["proposal"]
    template, refused = started["client_files"]
    assert template["template"] is True and template["id"] and template["problem"] is None
    assert refused["id"] is None and "unsupported" in refused["problem"]
    pid = started["project_id"]
    files = c.get(f"/api/v1/projects/{pid}/client-data", headers=H).json()["data"]["files"]
    assert [f["file"] for f in files] == ["ModelerOne_ClientData.xlsx"]



def test_a_client_zip_keeps_its_file_names_and_its_dat_tables_are_read(client, api_settings, tmp_path):
    """The owner's upload (2026-11-27): the ZIP's names came out garbled ("ΓÇô" for "–", written as UTF-8 without the
    flag that says so) and its .dat tables were "Not read: unsupported file type .dat". With the intake pipeline on, as
    the server runs it (a ZIP is expanded member by member)."""
    import io
    import zipfile

    from modeler_project import Workspace, intake_pipeline

    api_settings(read_root=str(tmp_path), execution_backend="local", intake_pipeline="both")

    class Unflagged(zipfile.ZipInfo):
        def _encodeFilenameFlags(self):
            return self.filename.encode("cp437"), self.flag_bits & ~0x800   # zipfile sets it for a non-ASCII name

    table = "Client/Part D/17-06-138 – Cinacalcet - Concentration Table.dat"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(Unflagged(table.encode("utf-8").decode("cp437"), date_time=(1980, 1, 1, 0, 0, 0)),
                         b"Subject\tTime (h)\tConc (ng/mL)\n101\t0.5\t12.3\n101\t1\t25.1\n102\t0.5\t11.8\n")
        archive.writestr(zipfile.ZipInfo("Client/Part D/PK Data for SAS.DAT", date_time=(1980, 1, 1, 0, 0, 0)),
                         b"\x00\x00\x00\x01SAS\x00" + bytes(range(256)) * 4)
    c, _ = client
    answer = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Cinacalcet", "extract": "false"},
                    files=[("files", ("proposal.txt", PROPOSAL, "text/plain")),
                           ("client_files", ("Client.zip", buffer.getvalue(), "application/zip"))])
    assert answer.status_code == 201, answer.text
    files = {f["file"]: f for f in answer.json()["data"]["client_files"]}
    read, binary = files[f"Client.zip/{table}"], files["Client.zip/Client/Part D/PK Data for SAS.DAT"]
    assert read["problem"] is None and read["id"]
    assert binary["id"] is None and "is not text" in binary["problem"]
    assert not any("ΓÇô" in name for name in files)
    pid, store = answer.json()["data"]["project_id"], client[1]
    for _ in range(6000):     # the pipeline's background jobs finish before the test's store goes
        if not (jobs.running(store, "t1", pid, "intake") or jobs.running(store, "t1", pid, "reading")
                or intake_pipeline.pending(Workspace(store, "t1", pid))):
            break
        time.sleep(0.01)

def test_documents_extraction_items_and_questions_answer_through_their_typed_models(client, monkeypatch):
    # phase 6b: every brief route answers through its response model (the conftest guard compares each answer with
    # what the handler returned); these four had no test that called them
    c, store = client
    started_jobs = []
    monkeypatch.setattr(brief_api, "run_extraction", lambda *args, **kwargs: started_jobs.append(kwargs))  # no PubChem
    pid = _initiate(c)
    added = c.post(f"/api/v1/projects/{pid}/documents", headers=H, data={"role": "annex"},
                   files=[("files", ("annex.txt", b"Annex: assay validation of EX-101.", "text/plain"))])
    assert added.status_code == 201 and [d["role"] for d in added.json()["data"]["documents"]] == ["annex"]

    started = c.post(f"/api/v1/projects/{pid}/brief:extract", headers=H, json={"context_note": "annex added"})
    assert started.status_code == 202 and started.json()["data"]["agents"] is False
    for _ in range(100):  # the background job ends at once; wait so it never overlaps the edits below
        if started_jobs and not jobs.running(store, "t1", pid, "extraction"):
            break
        time.sleep(0.01)
    assert started_jobs[0]["context_note"] == "annex added"

    item = {"changes": [{"path": "products[0].name", "status": "EDITED", "value": "50 mg tablet", "note": "from the PO"}],
            "reason": "first product"}
    assert c.put(f"/api/v1/projects/{pid}/brief", headers=H, json=item).status_code == 200
    removed = c.post(f"/api/v1/projects/{pid}/brief/items:remove", headers=H,
                     json={"group": "products", "index": 0, "reason": "entered twice"}).json()["data"]
    assert removed["brief"]["groups"].get("products", []) == []

    from modeler_project import ArtifactKind, Workspace
    from modeler_project.brief import ProjectBrief, Question

    ws = Workspace(store, "t1", pid)
    latest = ws.latest(ArtifactKind.BRIEF, "main")
    brief = ProjectBrief.from_content(latest.content)
    brief = brief.model_copy(update={"questions": (Question(id="q1", field="qoi.text", question="Which dose?"),)})
    ws.commit(ArtifactKind.BRIEF, "main", brief.to_content(), derived_from=latest.derived_from, actor="agent:t",
              reason="question raised")
    answered = c.post(f"/api/v1/projects/{pid}/brief/questions/q1", headers=H, json={"answer": "50 mg"}).json()["data"]
    assert answered["summary"]["open_questions"] == 0


def test_an_extraction_running_on_another_worker_is_shown_and_not_started_twice(client):
    # phase 8 (C8): the job's lease lives under the store's root, so a worker that did not start it sees it running
    # and refuses a second start with the same 409 (a lease another worker renewed just now)
    import json as _json
    from datetime import UTC, datetime

    from modeler_storage.jobs import FileJobRegistry

    c, store = client
    pid = _initiate(c)
    lease = FileJobRegistry(store.root)._path("t1", pid, "extraction")
    lease.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).isoformat()
    lease.write_text(_json.dumps({"owner": "worker-2:4242:x", "host": "worker-2", "pid": 4242, "started_at": now,
                                  "heartbeat_at": now}))
    assert c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]["extraction_running"] is True
    second = c.post(f"/api/v1/projects/{pid}/brief:extract", headers=H, json={"context_note": ""})
    assert second.status_code == 409 and "already running" in second.json()["detail"]


def test_two_quick_edits_of_the_brief_both_land(client, monkeypatch):
    """The Start screen saves each pick at once: two edits a moment apart must both be kept. Each reads, changes and
    commits the latest brief; the later one, built on the version before the other, used to overwrite it silently."""
    import threading

    c, _ = client
    pid = _initiate(c)
    real = brief_api._apply_changes
    first = threading.Event()

    def slow(brief, changes, by):              # the first edit reads, then waits while the second one runs
        if not first.is_set():
            first.set()
            time.sleep(0.5)
        return real(brief, changes, by)

    monkeypatch.setattr(brief_api, "_apply_changes", slow)
    edits = [{"path": "scope.pbpk_model", "status": "EDITED", "value": "full"},
             {"path": "scope.site_of_action", "status": "EDITED", "value": "systemic"}]
    answers: list[int] = []

    def put(change):
        answers.append(c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={"changes": [change]}).status_code)

    threads = [threading.Thread(target=put, args=(edits[0],))]
    threads[0].start()
    first.wait(5)
    threads.append(threading.Thread(target=put, args=(edits[1],)))
    threads[1].start()
    for t in threads:
        t.join(10)
    fields = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]["brief"]["fields"]
    assert answers == [200, 200]
    assert (fields["scope.pbpk_model"]["value"], fields["scope.site_of_action"]["value"]) == ("full", "systemic")


def test_an_edit_made_while_the_agent_merges_its_reading_is_kept(client, monkeypatch):
    """A1 runs while the person picks on the Start screen. Its result is merged into the latest brief and committed
    under the same lock as the person's edits, so an edit landing meanwhile is never overwritten by the merge."""
    import threading

    c, store = client
    pid = _initiate(c)
    real = brief_api._merge_agent_result
    merging = threading.Event()

    def slow(latest, brief, accepted_paths):     # A1 has read the latest brief and is merging into it
        merging.set()
        time.sleep(0.5)
        return real(latest, brief, accepted_paths)

    def no_pubchem(name):
        raise IdentityError("PubChem is not reachable from this host")

    monkeypatch.setattr(brief_api, "_merge_agent_result", slow)
    agent = threading.Thread(target=brief_api.run_extraction, args=(store, "t1", pid),
                             kwargs={"by": "u1", "fetch_identity": no_pubchem})
    agent.start()
    merging.wait(5)
    edit = c.put(f"/api/v1/projects/{pid}/brief", headers=H,
                 json={"changes": [{"path": "scope.pbpk_model", "status": "EDITED", "value": "full"}]})
    agent.join(10)
    fields = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]["brief"]["fields"]
    assert edit.status_code == 200
    assert fields["scope.pbpk_model"]["value"] == "full"


def test_the_library_lists_each_document_with_who_added_it_and_what_cites_it(client):
    # docs/plans/2026-10-28-project-document-library.md, PR 1: the table the library page shows
    c, _ = client
    pid = _initiate(c)
    docs = c.get(f"/api/v1/projects/{pid}/library", headers=H).json()["data"]["documents"]
    assert sorted(d["role"] for d in docs) == ["context", "proposal"]
    proposal = next(d for d in docs if d["role"] == "proposal")
    assert (proposal["name"], proposal["source"], proposal["added_by"], proposal["versions"]) == ("proposal.txt", "person",
                                                                                                    "u1", 1)
    assert proposal["contributions"] == []                     # nothing is read from it yet (agents off)


def test_add_data_says_what_a_file_relates_to_and_a_withdrawn_document_is_kept_and_hidden_from_a1(client):
    # docs/plans/2026-10-28-project-document-library.md, PR 2: the owner's answers 11 (roles + what it relates to) and
    # 12 (withdrawn with a reason, never erased, hidden from the agents)
    c, store = client
    pid = _initiate(c)
    upload = c.post(f"/api/v1/projects/{pid}/documents", headers=H, data={"role": "annex", "step": "inputs", "task": "Formulations"},
                    files=[("files", ("f2.md", b"Formulation F2: 50 mg ER tablet.", "text/markdown"))])
    assert upload.status_code == 201 and upload.json()["data"]["documents"][0]["withdrawn"] is False
    client_file = c.post(f"/api/v1/projects/{pid}/client-data", headers=H, data={"step": "inputs"},
                         files=[("files", ("notes.csv", b"time,conc\n1,2\n", "text/csv"))])
    assert client_file.status_code == 201, client_file.text
    for data, problem in (({"step": "model"}, "relates to"), ({"task": "Formulations"}, "name the step")):
        bad = c.post(f"/api/v1/projects/{pid}/documents", headers=H, data={"role": "annex", **data},
                     files=[("files", ("x.md", b"x", "text/markdown"))])
        assert bad.status_code == 422 and problem in bad.json()["detail"]
    rows = {d["name"]: d for d in c.get(f"/api/v1/projects/{pid}/library", headers=H).json()["data"]["documents"]}
    assert rows["f2.md"]["relates_to"] == {"step": "inputs", "task": "Formulations"}
    assert rows["notes.csv"]["relates_to"] == {"step": "inputs", "task": ""} and rows["notes.csv"]["role"] == "client_file"
    assert rows["proposal.txt"]["relates_to"] is None and rows["proposal.txt"]["withdrawn"] is None

    proposal = rows["proposal.txt"]["sha256"]
    assert c.post(f"/api/v1/projects/{pid}/documents/{proposal}:withdraw", headers=H, json={"reason": ""}).status_code == 422
    assert c.post(f"/api/v1/projects/{pid}/documents/{'0' * 64}:withdraw", headers=H, json={"reason": "x"}).status_code == 404
    done = c.post(f"/api/v1/projects/{pid}/documents/{proposal}:withdraw", headers=H, json={"reason": "superseded by v2"})
    assert done.status_code == 200 and done.json()["data"]["withdrawn"]["reason"] == "superseded by v2"
    listed = {d["name"]: d for d in c.get(f"/api/v1/projects/{pid}/documents", headers=H).json()["data"]["documents"]}
    assert listed["proposal.txt"]["withdrawn"] is True and listed["f2.md"]["withdrawn"] is False
    history = c.get(f"/api/v1/projects/{pid}/audit", headers=H).json()["data"]["events"]
    assert any(e["action"] == "document.withdraw" and e["reason"] == "superseded by v2" for e in history)

    seen: list[str] = []

    class Scripted:
        provider, model = "test", "scripted"

        def __init__(self):
            self.turns = [[("list_documents", {}), ("read_page", {"doc_sha256": proposal, "page": 1})], []]

        def complete(self, messages, tools):
            seen.extend(str(m.get("content", "")) for m in messages if m.get("role") == "tool")
            calls = self.turns.pop(0) if self.turns else []   # the focused passes find nothing more
            return ChatResult(content="done", finish_reason="", model="s", usage={"input_tokens": 1, "output_tokens": 1},
                              tool_calls=tuple(ToolCall(id=f"c{i}", name=n, arguments=a) for i, (n, a) in enumerate(calls)))

    def no_pubchem(name):
        raise IdentityError("PubChem is not reachable from this host")

    brief_api.run_extraction(store, "t1", pid, by="u1", model=Scripted(), fetch_identity=no_pubchem)
    listing, page = seen[:2]
    assert "f2.md" in listing and "proposal.txt" not in listing                 # A1 does not see the withdrawn file
    assert page.startswith("ERROR: no such document page")

    back = c.post(f"/api/v1/projects/{pid}/documents/{proposal}:restore", headers=H, json={"reason": "v2 was withdrawn"})
    assert back.status_code == 200 and back.json()["data"]["withdrawn"] is None


def test_files_are_tagged_at_upload_code_proposes_another_tag_and_the_person_keeps_one(client):
    # plan 2026-11-03 §3.1 (the owner, 2026-11-03): tags on the "Start from proposal" page and in "+ Add data"; a hint
    # for reading the file, not a fact; another tag from the content, quoted; changed later with no reason asked
    import io
    import json

    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Conc"
    sheet.append(["Subject", "Time (h)", "Conc (ng/mL)"])
    sheet.append(["101-001", 1, 39.8])
    raw = io.BytesIO()
    book.save(raw)
    c, _ = client
    tags = {"Data_Q3_final.xlsx": {"kind": "other"}, "EXZ-101_notes.csv": {"kind": "clinical", "study": "EXZ-101"}}
    started = c.post("/api/v1/projects:initiate", headers=H,
                     data={"drug_name": "Exampleamide", "extract": "false", "tags": json.dumps(tags)},
                     files=[("files", ("proposal.txt", PROPOSAL, "text/plain")),
                            ("client_files", ("Data_Q3_final.xlsx", raw.getvalue(), "application/octet-stream")),
                            ("client_files", ("EXZ-101_notes.csv", b"time,conc\n1,2\n", "text/csv"))])
    assert started.status_code == 201, started.text
    files = {f["file"]: f for f in started.json()["data"]["client_files"]}
    data_q3, notes = files["Data_Q3_final.xlsx"], files["EXZ-101_notes.csv"]
    assert data_q3["tag"]["kind"] == "other" and data_q3["tag"]["by"] == "u1"
    assert data_q3["tag_proposal"]["kind"] == "clinical" and "“Conc”" in data_q3["tag_proposal"]["why"]
    assert (notes["tag"]["kind"], notes["tag"]["study"]) == ("clinical", "EXZ-101") and data_q3["needs_ocr"] is False
    pid = started.json()["data"]["project_id"]
    rows = {d["name"]: d for d in c.get(f"/api/v1/projects/{pid}/library", headers=H).json()["data"]["documents"]}
    sha = rows["Data_Q3_final.xlsx"]["sha256"]
    assert rows["Data_Q3_final.xlsx"]["tag_proposal"]["decided"] == "open"

    used = c.post(f"/api/v1/projects/{pid}/documents/{sha}:tag", headers=H, json={"kind": "clinical", "study": "EXZ-101"})
    assert used.status_code == 200, used.text
    assert used.json()["data"]["tag"]["study"] == "EXZ-101" and used.json()["data"]["tag_proposal"]["decided"] == "used"
    assert c.post(f"/api/v1/projects/{pid}/documents/{sha}:tag", headers=H, json={"kind": "lab"}).status_code == 422
    assert c.post(f"/api/v1/projects/{pid}/documents/{'0' * 64}:tag", headers=H, json={"kind": "other"}).status_code == 404

    added = c.post(f"/api/v1/projects/{pid}/client-data", headers=H,
                   data={"step": "inputs", "tags": json.dumps({"diss.csv": {"kind": "formulation"}})},
                   files=[("files", ("diss.csv", b"time,dissolved\n10,41\n", "text/csv"))])
    assert added.status_code == 201, added.text
    assert added.json()["data"]["read"][0]["tag"]["kind"] == "formulation"
    bad = c.post(f"/api/v1/projects/{pid}/client-data", headers=H, data={"tags": "{not json"},
                 files=[("files", ("x.csv", b"a\n1\n", "text/csv"))])
    assert bad.status_code == 422 and "tags" in bad.json()["detail"]


def test_a_project_started_with_its_readers_starts_the_compound_search_too(client, monkeypatch):
    """Build B (plan 2026-11-05 §3.3; the owner, 2026-11-05): the compound's values are searched from the project's
    start, in the background, while the person and A1 work on Start."""
    from modeler_api import brief_api

    started: list[tuple[str, str]] = []
    monkeypatch.setattr(brief_api, "_start_extraction", lambda *a, **k: {"started": True, "agents": False, "problem": None})
    monkeypatch.setattr(brief_api, "start_compound_job",
                        lambda store, tenant, project, *, by: started.append((project, by)) or True)
    c, _ = client
    answer = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide"},
                    files=[("files", ("proposal.txt", PROPOSAL, "text/plain"))])
    assert answer.status_code == 201, answer.text
    # the search's runs name the person who started the project (the admin console's usage per person)
    assert [p for p, _by in started] == [answer.json()["data"]["project_id"]] and started[0][1]
    quiet = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false"},
                   files=[("files", ("proposal.txt", PROPOSAL, "text/plain"))])
    assert quiet.status_code == 201 and len(started) == 1                     # no readers asked: nothing starts


ER_PROPOSAL = (b"Objective: to evaluate, through virtual bioequivalence, whether the 50 mg ER tablet is bioequivalent to the "
               b"reference.\nThe results are intended to support the regulatory submission to Health Canada.\n")


def _initiate_er(c) -> str:
    response = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false"},
                      files=[("files", ("proposal.txt", ER_PROPOSAL, "text/plain"))])
    assert response.status_code == 201, response.text
    return response.json()["data"]["project_id"]


def _no_pubchem(name):
    raise IdentityError("PubChem is not reachable from this host")


@pytest.mark.req("T-50")
def test_the_agent_drafts_the_model_risk_from_the_question_code_read_when_it_left_the_question_empty(client):
    # the owner, 2026-11-07: the model risk stayed empty because the agent's own read left the question empty; code reads
    # the question before the agent drafts the risk, so the draft always has its basis
    c, store = client
    pid = _initiate_er(c)

    class Scripted:
        provider, model = "test", "scripted"

        def complete(self, messages, tools):
            asked = "Call draft_risk_assessment once now" in str(messages[1]["content"]) and len(messages) == 2
            calls = [("draft_risk_assessment", {
                "influence": "medium", "how_the_model_is_used": "The model supports the submission alongside the clinical data",
                "consequence": "medium", "what_a_wrong_decision_means": "A wrong decision changes exposure in patients"})] if asked else []
            return ChatResult(content="done", finish_reason="", model="s", usage={"input_tokens": 1, "output_tokens": 1},
                              tool_calls=tuple(ToolCall(id="c", name=n, arguments=a) for n, a in calls))

    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=Scripted(), fetch_identity=_no_pubchem)
    fields = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]["brief"]["fields"]
    assert fields["qoi.context_of_use"]["by"] == "code:start-reading"                # code read it, not the agent
    suggested = fields["m15.influence_suggested"]
    assert suggested["status"] == "DRAFTED" and suggested["value"] == "medium" and suggested["by"].startswith("agent:")
    assert result["drafted_by_code"] >= 2


@pytest.mark.req("T-50")
def test_with_agents_off_the_m15_rule_drafts_the_model_risk(client):
    c, store = client
    pid = _initiate_er(c)
    result = brief_api.run_extraction(store, "t1", pid, by="u1", model=None, fetch_identity=_no_pubchem)
    view = c.get(f"/api/v1/projects/{pid}/brief", headers=H).json()["data"]
    fields = view["brief"]["fields"]
    assert (fields["m15.influence_suggested"]["value"], fields["m15.consequence_suggested"]["value"]) == ("medium", "medium")
    assert fields["m15.influence"]["by"] == "code:m15-draft-rule" and "UNVERIFIED" in fields["m15.influence"]["note"]
    assert "m15.risk_justification" not in [p for p, f in fields.items() if f.get("by") == "code:m15-draft-rule"]  # equal
    assert "drafted by code" in c.get(f"/api/v1/projects/{pid}/artifacts/brief/main", headers=H).json()["data"]["reason"]
    assert result["drafted_by_code"] > 4


@pytest.mark.req("T-47")
def test_a_document_added_to_be_read_for_data_keeps_its_role_and_is_queued_for_the_agent(client):
    # plan 2026-11-10, R2 (the owner's decision 1): "Add data" reads documents for data by default; the API reads them
    # when asked (`read`), a PDF, Word file or workbook only, its library role kept
    from modeler_project import Workspace
    from modeler_project.client_data import submissions
    from modeler_project.delivery_eval import synthetic_pdf
    from modeler_project.reading_queue import ReadingQueue

    c, store = client
    pid = _initiate(c)
    pdf = synthetic_pdf([["Study EX-101 outlier report: subject 7 excluded from the PK analysis."]])
    added = c.post(f"/api/v1/projects/{pid}/documents", headers=H, data={"role": "annex", "read": "true"}, files=[
        ("files", ("EX-101 outlier report.pdf", pdf, "application/pdf")),
        ("files", ("notes.md", b"# Notes\nNothing to read for data.", "text/markdown"))])
    assert added.status_code == 201, added.text
    data = added.json()["data"]
    assert [d["role"] for d in data["documents"]] == ["annex", "annex"]           # the role the person chose is kept
    assert data["reading"] == ["EX-101 outlier report.pdf"]
    assert data["not_read"] == ["notes.md: not read for data (only PDF, Word and workbook files are)"]
    ws = Workspace(store, "t1", pid)
    assert [f["file"] for f in submissions(ws)] == ["EX-101 outlier report.pdf"]  # a client file for the reading agent
    assert [(i.file, i.task, i.state) for i in ReadingQueue(ws).items()] == [("EX-101 outlier report.pdf", "arrival", "queued")]

    kept = c.post(f"/api/v1/projects/{pid}/documents", headers=H, data={"role": "annex"},     # not asked: only stored
                  files=[("files", ("other.pdf", synthetic_pdf([["Another annex."]]), "application/pdf"))]).json()["data"]
    assert kept["reading"] == [] and kept["not_read"] == [] and len(ReadingQueue(ws).items()) == 1
    proposal = c.post(f"/api/v1/projects/{pid}/documents", headers=H, data={"role": "proposal", "read": "true"},
                      files=[("files", ("p2.pdf", synthetic_pdf([["A second proposal."]]), "application/pdf"))]).json()["data"]
    assert proposal["reading"] == []                                               # the proposal has its own reader (A1)


CLIENT_CSV = b"Subject,Time (h),Conc (ng/mL)\n101,0.5,12.3\n101,1,25.1\n102,0.5,11.8\n"


def _start_with_room(c, *, client_files) -> dict:
    answer = c.post("/api/v1/projects:initiate", headers=H,
                    data={"drug_name": "Exampleamide", "extract": "false", "dataroom": "true",
                          "tags": '{"pk.csv": {"kind": "clinical", "study": "EX-101"}}'},
                    files=[("files", ("proposal.txt", PROPOSAL, "text/plain")), *client_files])
    assert answer.status_code == 201, answer.text
    return answer.json()["data"]


def _room_idle(store, pid: str) -> None:
    for _ in range(6000):    # the run's background job ends before the test's store goes
        if not jobs.running(store, "t1", pid, "dataroom"):
            return
        time.sleep(0.01)


def test_with_dataroom_the_clients_files_go_to_the_data_room_untagged_and_its_run_starts(client):
    """The owner's D1 and D2 (2026-11-27; plan 2026-11-27 step 1): one way in. The client's files are the Data room's
    uploads, as they came, with no tag (A7 sorts them); its run starts at once (agents off here: code reads the files,
    each agent's stage says it has no model). The earlier reader takes none of them, so nothing waits on Inputs twice."""
    from modeler_project import Workspace
    from modeler_project.dataroom import DataRoomStore

    c, store = client
    data = _start_with_room(c, client_files=[("client_files", ("pk.csv", CLIENT_CSV, "text/csv")),
                                             ("client_files", ("Table 2.dat", b"a\tb\tc\n1\t2\t3\n4\t5\t6\n", "text/plain"))])
    pid = data["project_id"]
    assert data["client_files"] == []
    assert data["dataroom"] == {"uploads": 2, "run": "started", "problem": ""}
    room = DataRoomStore(Workspace(store, "t1", pid))
    assert sorted(u["name"] for u in room.uploads()) == ["Table 2.dat", "pk.csv"]
    runs = [r.event for r in store.audit("t1").records() if r.event.action == "dataroom.run"]
    assert [(e.actor, e.resource_id) for e in runs] == [("u1", f"{pid}/run")]
    _room_idle(store, pid)
    run = c.get(f"/api/v1/projects/{pid}/dataroom/run", headers=H).json()["data"]
    assert run["state"] != "running" and run["stages"][0]["id"] == "read"
    # the proposal is still read for the brief; no client file is in the library, tagged, or queued for Inputs
    docs = c.get(f"/api/v1/projects/{pid}/documents", headers=H).json()["data"]["documents"]
    assert [d["role"] for d in docs] == ["proposal"]


def test_with_dataroom_the_run_starts_whatever_it_may_cost(client, monkeypatch):
    """The owner, 2026-11-28: "no need to show this to the user, irrespective of cost ... continue to start the run". No
    estimate is made at the start (one that would fail here), and the run starts; the paid models' run and month caps
    still pause a run that reaches one (`platform_settings.PaidCaps`)."""
    def no_estimate(room):
        raise AssertionError("the start makes no estimate")

    monkeypatch.setattr(brief_api.agent_jobs, "dataroom_estimate", no_estimate)
    c, store = client
    data = _start_with_room(c, client_files=[("client_files", ("pk.csv", CLIENT_CSV, "text/csv"))])
    assert data["dataroom"]["run"] == "started"
    _room_idle(store, data["project_id"])


def test_without_client_files_dataroom_changes_nothing(client):
    c, _ = client
    data = _start_with_room(c, client_files=[])
    assert data["dataroom"] is None and data["client_files"] == []


def test_a_person_cannot_set_a_scenarios_studies(client):
    c, _store = client
    pid = _initiate(c)
    url, head = f"/api/v1/projects/{pid}/brief", f"/api/v1/projects/{pid}/artifacts/brief/main"
    routed = c.put(url, headers=H, json={"changes": [{"path": "scenarios[0].route", "status": "EDITED", "value": "oral"}]})
    assert routed.status_code == 200
    version = c.get(head, headers=H).json()["data"]["version"]
    refused = c.put(url, headers=H, json={"changes": [{"path": "scenarios[0].studies", "status": "EDITED", "value": ["EX-01"]}]})
    assert refused.status_code == 422 and "kept by code from the Data room" in refused.json()["detail"]
    assert c.get(head, headers=H).json()["data"]["version"] == version


def test_a_zip_marked_as_the_proposal_is_read_member_by_member(client):
    """T18b-4 (v2 S13): a ZIP in `files` is the proposal: each readable member becomes a proposal document."""
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("TP-1/proposal.txt", PROPOSAL)
        z.writestr("TP-1/annex.md", "# Annex\nDose 50 mg.")
        z.writestr("__MACOSX/._proposal.txt", b"x")
    c, _ = client
    r = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false"},
               files=[("files", ("delivery.zip", buf.getvalue(), "application/zip"))])
    assert r.status_code == 201, r.text
    names = sorted(d["name"] for d in r.json()["data"]["documents"])
    assert names == ["annex.md", "proposal.txt"]


def test_a_zip_with_nothing_readable_as_a_proposal_is_refused(client):
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("data.bin", b"\x00\x01\x02")
    c, _ = client
    r = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "X", "extract": "false"},
               files=[("files", ("delivery.zip", buf.getvalue(), "application/zip"))])
    assert r.status_code == 422
    assert "delivery.zip" in r.text
