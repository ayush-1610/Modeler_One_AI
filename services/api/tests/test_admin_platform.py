"""The admin console's C and D (docs/plans/2026-11-10-admin-console.md): each agent's model chosen in the console, and
the providers' keys kept sealed under the master key, write-only, rotated (add, test, make active, retire). Only
`modeler-admin` opens them; every change needs a fresh step-up and is an audit event naming no secret."""

from __future__ import annotations

import base64
import json
import logging
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from modeler_api import agent_jobs
from modeler_api import platform_settings as ps
from modeler_api.auth import get_verifier
from modeler_api.main import app

pytestmark = pytest.mark.req("T-05")

MASTER = base64.b64encode(b"m" * 32).decode()
SECRET = "sk-litellm-0123456789-abcd"
FAKE_BEDROCK = "b" * 16                   # a made-up key, built so the secret scan does not read it as one
PEOPLE = {"owner": ("platform", ["modeler-admin"]), "ana": ("acme", ["modeler-viewer", "modeler-curator"])}


class _Verifier:
    """`Bearer owner` is the platform's owner with a fresh step-up; `Bearer owner-stale` without one."""

    def verify(self, token: str) -> dict:
        who = token.removesuffix("-stale")
        tenant, roles = PEOPLE[who]
        fresh = not token.endswith("-stale")
        return {"sub": who, "name": who.title(), "tenant_id": tenant, "realm_access": {"roles": roles}, "projects": [],
                "acr": "loa2" if fresh else "loa1", "auth_time": int(time.time()) if fresh else None}


@pytest.fixture
def client(tmp_path, api_settings):
    api_settings(read_root=str(tmp_path), master_key=MASTER)
    app.dependency_overrides[get_verifier] = _Verifier
    yield TestClient(app)
    app.dependency_overrides.clear()


def _as(who: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {who}"}


def _litellm(client: TestClient, key: str = SECRET) -> str:
    body = {"provider": "litellm", "label": "proxy on the server", "reason": "first key",
            "fields": {"base_url": "http://127.0.0.1:4000/v1", "key": key}}
    page = client.post("/api/v1/admin/keys", json=body, headers=_as("owner"))
    assert page.status_code == 200, page.text
    return page.json()["data"]["keys"][0]["id"]


def _audit(tmp_path) -> list[dict]:
    lines = (tmp_path / "platform" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line)["event"] for line in lines]


def test_keys_are_sealed_shown_by_their_last_four_characters_and_never_answered(client, tmp_path):
    key_id = _litellm(client)
    stored = (tmp_path / "_platform" / "keys.json").read_text(encoding="utf-8")
    assert SECRET not in stored and "sealed" in stored
    page = client.get("/api/v1/admin/keys", headers=_as("owner"))
    assert SECRET not in page.text
    (key,) = page.json()["data"]["keys"]
    assert (key["id"], key["state"], key["last4"], key["plain"]) == (key_id, "new", {"key": "abcd"},
                                                                     {"base_url": "http://127.0.0.1:4000/v1"})
    assert page.json()["data"]["master_key"] is True
    # the audit trail names the key by its last 4 characters, never its secret
    (event,) = [e for e in _audit(tmp_path) if e["action"] == "admin.key.add"]
    assert event["after"]["last4"] == {"key": "abcd"} and event["reason"] == "first key" and SECRET not in json.dumps(event)
    # the platform's folder is not a company
    assert [c["tenant_id"] for c in client.get("/api/v1/admin/overview", headers=_as("owner")).json()["data"]["companies"]] \
        == ["platform"]


def test_rotation_a_new_key_made_active_retires_the_old_one_and_an_old_active_key_is_due(client, tmp_path):
    first = _litellm(client)
    assert client.post(f"/api/v1/admin/keys/{first}:activate", json={"reason": "in use"}, headers=_as("owner")).status_code == 200
    second = _litellm(client, "sk-litellm-rotated-wxyz")
    page = client.post(f"/api/v1/admin/keys/{second}:activate", json={"reason": "rotation"}, headers=_as("owner")).json()
    states = {k["id"]: k["state"] for k in page["data"]["keys"]}
    assert states == {first: "retired", second: "active"}
    again = client.post(f"/api/v1/admin/keys/{first}:activate", json={"reason": "back"}, headers=_as("owner"))
    assert again.status_code == 409 and "only a new key" in again.json()["detail"]
    store = ps.KeyStore(str(tmp_path), MASTER)
    later = datetime.now(UTC) + timedelta(days=ps.ROTATE_AFTER_DAYS)
    (active,) = [k for k in store.view(later) if k["state"] == "active"]
    assert active["due"] is True and active["active_days"] >= ps.ROTATE_AFTER_DAYS
    assert client.post(f"/api/v1/admin/keys/{second}:retire", json={"reason": "leaked"},
                       headers=_as("owner")).json()["data"]["keys"][0]["state"] == "retired"
    assert [e["action"] for e in _audit(tmp_path)].count("admin.key.activate") == 2


def test_an_agent_runs_on_the_model_and_active_key_the_console_sets_without_a_restart(client, tmp_path):
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert [a["provider"] for a in page["agents"]] == ["environment"] * len(ps.AGENTS)   # as the server's environment says
    off = client.put("/api/v1/admin/agents/A1", json={"provider": "off", "reason": "A1 paused"}, headers=_as("owner"))
    assert off.json()["data"]["agents"][0]["runs_on"] == {"enabled": False, "problem": "off in the admin console (A1 paused)"}
    assert agent_jobs.chat_model("A1") == (None, None)
    on = client.put("/api/v1/admin/agents/A1", json={"provider": "litellm", "model": "qwen-coder", "reason": "back on"},
                    headers=_as("owner")).json()["data"]
    assert "no active key" in on["agents"][0]["runs_on"]["problem"]
    key_id = _litellm(client)
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    model, problem = agent_jobs.chat_model("A1")
    assert problem is None and (model.provider, model.model, model.base_url) == ("litellm", "qwen-coder",
                                                                                 "http://127.0.0.1:4000/v1")
    assert agent_jobs.chat_model("A2")[0] is None        # A2 still follows the environment (no provider set in tests)
    history = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]["history"]
    assert [(h["agent"], h["provider"], h["reason"]) for h in history] == [("A1", "litellm", "back on"), ("A1", "off", "A1 paused")]
    assert client.put("/api/v1/admin/agents/A11", json={"provider": "off", "reason": "x"},
                      headers=_as("owner")).status_code == 409


def test_a_projects_pages_say_why_the_agents_are_off_in_words_and_the_admin_console_names_the_setting(client, monkeypatch, caplog):
    """Final review round 7: a hover title on Client files read "agents are off (MODELER_LLM_PROVIDER not set)". A
    project's pages say it in words; the admin console still names the setting (and the server's log does)."""
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    page = agent_jobs.agents_status("A4")
    assert page == {"enabled": False, "problem": agent_jobs.AGENTS_OFF} and "MODELER_" not in page["problem"]
    assert "MODELER_LLM_PROVIDER" in agent_jobs.agents_status("A4", admin=True)["problem"]
    with caplog.at_level(logging.INFO, logger="modeler_api.agent_jobs"):
        agent_jobs.log_agents_status()                       # at the server's start, by the setting to change
    assert "MODELER_LLM_PROVIDER not set" in caplog.text
    monkeypatch.setattr(agent_jobs, "chat_model", lambda agent=None: (None, "MODELER_LLM_PROVIDER=bedrock needs BEDROCK_REGION"))
    assert agent_jobs.agents_status("A4")["problem"] == agent_jobs.AGENTS_MISCONFIGURED
    assert "BEDROCK_REGION" in agent_jobs.agents_status("A4", admin=True)["problem"]


def test_a_key_test_says_whether_it_answers_and_is_kept_with_the_key(client, monkeypatch, tmp_path):
    key_id = _litellm(client)
    seen: list[tuple[str, dict]] = []
    monkeypatch.setattr(agent_jobs, "test_key",
                        lambda provider, fields: seen.append((provider, fields)) or (True, "answers", ["qwen-coder"]))
    (key,) = client.post(f"/api/v1/admin/keys/{key_id}:test", headers=_as("owner")).json()["data"]["keys"]
    assert seen == [("litellm", {"base_url": "http://127.0.0.1:4000/v1", "key": SECRET})]     # opened for the test only
    assert (key["test_ok"], key["test_message"]) == (True, "answers") and key["tested_at"]
    # the ids it listed are kept on the key (not shown on the Keys page), for the Models page's pick list
    assert "served" not in key and ps.KeyStore(str(tmp_path), MASTER).records()[0]["served"] == ["qwen-coder"]


def test_only_the_owner_changes_settings_and_only_with_a_fresh_step_up(client):
    for method, path, body in (("get", "/api/v1/admin/agents", None), ("get", "/api/v1/admin/keys", None),
                               ("put", "/api/v1/admin/agents/A1", {"provider": "off", "reason": "x"})):
        assert client.request(method, path, json=body, headers=_as("ana")).status_code == 403
    stale = client.put("/api/v1/admin/agents/A1", json={"provider": "off", "reason": "x"}, headers=_as("owner-stale"))
    assert stale.status_code == 403 and stale.json()["detail"]["code"] == "STEP_UP_REQUIRED"
    added = client.post("/api/v1/admin/keys", json={"provider": "litellm", "reason": "x", "fields": {"base_url": "h", "key": "k"}},
                        headers=_as("owner-stale"))
    assert added.status_code == 403


def test_without_a_master_key_nothing_is_stored_and_a_wrong_one_opens_nothing(tmp_path, api_settings):
    with pytest.raises(ps.SettingsError, match="no master key"):
        ps.KeyStore(str(tmp_path), "").add("litellm", "", {"base_url": "h", "key": "k"}, by="owner")
    bedrock = {"aws_region": "ap-south-1", "api_key": FAKE_BEDROCK}
    record = ps.KeyStore(str(tmp_path), MASTER).add("bedrock", "", bedrock, by="owner")
    other = base64.b64encode(b"x" * 32).decode()
    with pytest.raises(ps.SettingsError, match="cannot be opened"):
        ps.KeyStore(str(tmp_path), other).fields(record["id"])
    with pytest.raises(ps.SettingsError, match="Bedrock API key, or an AWS access key"):
        ps.KeyStore(str(tmp_path), MASTER).add("bedrock", "", {"aws_region": "ap-south-1", "aws_access_key": "AKIA"}, by="owner")


def test_a_refused_key_is_never_echoed_back(client):
    # no reason: refused by the handler, not by the validator (whose 422 would repeat the body and its secret)
    refused = client.post("/api/v1/admin/keys", json={"provider": "litellm", "fields": {"base_url": "h", "key": SECRET}},
                          headers=_as("owner"))
    assert refused.status_code == 409 and SECRET not in refused.text
    wrong = client.post("/api/v1/admin/keys", json={"provider": "nope", "reason": "x", "fields": {"key": SECRET}},
                        headers=_as("owner"))
    assert wrong.status_code == 409 and SECRET not in wrong.text


def test_an_agent_on_claude_on_bedrock_takes_its_model_effort_fallback_and_the_active_bedrock_key(client):
    fields = {"aws_region": "ap-south-1", "api_key": FAKE_BEDROCK}
    page = client.post("/api/v1/admin/keys", json={"provider": "bedrock", "label": "AWS", "fields": fields, "reason": "Claude"},
                       headers=_as("owner")).json()["data"]
    key_id = page["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    body = {"provider": "bedrock", "model": "anthropic.claude-opus-5-5", "effort": "high",
            "fallback": "anthropic.claude-sonnet-5-5", "reason": "A1 on Claude"}
    row = client.put("/api/v1/admin/agents/A1", json=body, headers=_as("owner")).json()["data"]["agents"][0]
    assert (row["provider"], row["effort"], row["fallback"]) == ("bedrock", "high", "anthropic.claude-sonnet-5-5")
    assert row["runs_on"] == {"enabled": True, "provider": "bedrock", "model": "anthropic.claude-opus-5-5", "then": []}
    model, problem = agent_jobs.chat_model("A1")
    assert problem is None and (model.effort, model.fallback) == ("high", "anthropic.claude-sonnet-5-5")
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert "xhigh" in page["efforts"] and "anthropic.claude-haiku-5-5" in page["claude_models"]
    for wrong, why in (({"effort": "extreme"}, "effort is one of"),
                       ({"fallback": "anthropic.claude-opus-5-5"}, "must differ from the model")):
        refused = client.put("/api/v1/admin/agents/A1", json=body | wrong, headers=_as("owner"))
        assert refused.status_code == 409 and why in refused.json()["detail"]


def test_every_agent_switches_in_one_step_and_back_and_a_provider_without_an_active_key_is_refused(client, tmp_path):
    """The owner, 2026-11-11: switch between Claude on Bedrock and the in-house model easily, for when one is lost."""
    claude = {"provider": "bedrock", "model": "anthropic.claude-opus-5-5", "effort": "medium",
              "fallback": "anthropic.claude-sonnet-5-5", "reason": "Claude for every agent"}
    refused = client.put("/api/v1/admin/agents", json=claude, headers=_as("owner"))
    assert refused.status_code == 409 and "has no active key" in refused.json()["detail"]
    assert ps.AgentSettings(str(tmp_path)).doc()["current"] == {}                          # nothing changed
    stale = client.put("/api/v1/admin/agents", json=claude, headers=_as("owner-stale"))
    assert stale.status_code == 403 and stale.json()["detail"]["code"] == "STEP_UP_REQUIRED"

    fields = {"aws_region": "ap-south-1", "api_key": FAKE_BEDROCK}
    key_id = client.post("/api/v1/admin/keys", json={"provider": "bedrock", "fields": fields, "reason": "Claude"},
                         headers=_as("owner")).json()["data"]["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    page = client.put("/api/v1/admin/agents", json=claude, headers=_as("owner")).json()["data"]
    assert {(a["provider"], a["model"], a["effort"]) for a in page["agents"]} == {("bedrock", "anthropic.claude-opus-5-5", "medium")}
    assert all(agent_jobs.chat_model(a)[0].model == "anthropic.claude-opus-5-5" for a in ps.AGENTS)

    # Bedrock lost: every agent back on the server's own (in-house) model in one step, no key needed for that
    back = client.put("/api/v1/admin/agents", json={"provider": "environment", "reason": "Bedrock access lost"},
                      headers=_as("owner")).json()["data"]
    assert [a["provider"] for a in back["agents"]] == ["environment"] * len(ps.AGENTS)
    events = [e for e in _audit(tmp_path) if e["action"] == "admin.agent.set"]
    assert len(events) == 2 * len(ps.AGENTS) and {e["resource_id"] for e in events} == set(ps.AGENTS)
    assert events[-1]["after"] == {"provider": "environment", "model": "", "effort": "", "fallback": "", "every_agent": True}
    assert events[-1]["before"]["provider"] == "bedrock" and events[-1]["reason"] == "Bedrock access lost"
    assert client.put("/api/v1/admin/agents", json={"provider": "off", "reason": "x"}, headers=_as("ana")).status_code == 403


FAKE_GROQ = "g" * 20                      # a made-up key, built so the secret scan does not read it as one
GPT_OSS = {"provider": "groq", "model": "openai/gpt-oss-120b", "effort": "medium", "reason": "one-click switch"}


def test_the_data_rooms_five_agents_are_switched_each_on_its_own_by_their_run_names():
    """Plan 2026-11-21 v2 §9: A6 … A10, so a run named "A10-…" takes A10's setting, not A1's."""
    assert list(ps.AGENTS)[5:10] == ["A6", "A7", "A8", "A9", "A10"]
    assert list(ps.AGENTS)[10:] == ["reader_second"]      # T79: the second reading's model, set on purpose
    assert ps.AGENTS["A10"] == "A10 · Data room: writes findings and requests"
    assert [ps.agent_of(name) for name in ("A10-writer", "A1-proposal", "A9", "A6-question", "A11-x", "B1-y")] == [
        "A10", "A1", "A9", "A6", None, None]


def test_gpt_oss_on_groqcloud_takes_one_key_its_effort_and_runs_an_agent_from_the_console(client, tmp_path):
    keys = client.get("/api/v1/admin/keys", headers=_as("owner")).json()["data"]
    (groq,) = [p for p in keys["providers"] if p["id"] == "groq"]
    assert (groq["label"], groq["fields"]) == ("gpt-oss-120b on GroqCloud",
                                               [{"name": "api_key", "label": "GroqCloud API key", "secret": True, "required": True}])
    missing = client.post("/api/v1/admin/keys", json={"provider": "groq", "reason": "x", "fields": {}}, headers=_as("owner"))
    assert missing.status_code == 409 and "GroqCloud API key" in missing.json()["detail"]
    key_id = client.post("/api/v1/admin/keys", json={"provider": "groq", "fields": {"api_key": FAKE_GROQ}, "reason": "Groq"},
                         headers=_as("owner")).json()["data"]["keys"][0]["id"]
    assert FAKE_GROQ not in (tmp_path / "_platform" / "keys.json").read_text(encoding="utf-8")
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))

    row = next(a for a in client.put("/api/v1/admin/agents/A8", json=GPT_OSS, headers=_as("owner")).json()["data"]["agents"]
               if a["agent"] == "A8")
    assert (row["provider_label"], row["effort"], row["fallback"]) == ("gpt-oss-120b on GroqCloud", "medium", "")
    assert row["runs_on"] == {"enabled": True, "provider": "groq", "model": "openai/gpt-oss-120b", "then": []}
    assert ps.model_env(str(tmp_path), MASTER, "A8") == {"MODELER_LLM_PROVIDER": "groq", "GROQ_API_KEY": FAKE_GROQ,
                                                         "MODELER_LLM_MODEL": "openai/gpt-oss-120b", "MODELER_LLM_EFFORT": "medium"}
    model, problem = agent_jobs.chat_model("A8")
    assert problem is None and (model.base_url, model.reasoning_effort) == ("https://api.groq.com/openai/v1", "medium")
    # GroqCloud's efforts are its own (Claude's xhigh and max are not), and a fallback is Claude's alone
    for effort in ("xhigh", "max", "extreme"):
        refused = client.put("/api/v1/admin/agents/A8", json=GPT_OSS | {"effort": effort}, headers=_as("owner"))
        assert refused.status_code == 409 and "effort on GroqCloud is one of low, medium, high" in refused.json()["detail"]
    page = client.put("/api/v1/admin/agents/A8", json=GPT_OSS | {"effort": "", "fallback": "x", "reason": "its default"},
                      headers=_as("owner")).json()["data"]
    row = next(a for a in page["agents"] if a["agent"] == "A8")
    assert (row["effort"], row["fallback"], row["choice"]) == ("", "", "gpt-oss-120b")
    assert ps.model_env(str(tmp_path), MASTER, "A8")["MODELER_LLM_EFFORT"] == ""
    assert page["groq_efforts"] == ["low", "medium", "high"] and "xhigh" in page["efforts"]


def test_each_agent_row_offers_its_one_click_models_the_active_one_marked_and_a_keyless_one_said(client, tmp_path):
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    choices = {c["id"]: c for c in page["choices"]}
    assert [c["label"] for c in page["choices"]] == ["Qwen Coder", "Claude", "Claude Opus 5.5 (Claude API)",
                                                     "Claude Sonnet 5.5 (Claude API)", "gpt-oss-120b", "Nemotron Ultra"]
    assert {i: (c["provider"], c["model"], c["effort"]) for i, c in choices.items()} == {
        "qwen-coder": ("litellm", "qwen-coder", ""), "claude": ("bedrock", "anthropic.claude-opus-5-5", ""),
        "claude-api-opus": ("anthropic", "claude-opus-5-5", ""), "claude-api-sonnet": ("anthropic", "claude-sonnet-5-5", ""),
        "gpt-oss-120b": ("groq", "openai/gpt-oss-120b", "medium"),
        "nemotron-ultra": ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b", "")}
    assert all(c["tools"] for c in page["choices"]) and [i for i, c in choices.items() if c["reads_scans"]] == [
        "claude", "claude-api-opus", "claude-api-sonnet"]
    assert not any(c["has_active_key"] for c in page["choices"])          # no key yet: each button says "Add a key"
    assert {a["choice"] for a in page["agents"]} == {None}

    key_id = client.post("/api/v1/admin/keys", json={"provider": "groq", "fields": {"api_key": FAKE_GROQ}, "reason": "Groq"},
                         headers=_as("owner")).json()["data"]["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    page = client.put("/api/v1/admin/agents/A7", json=GPT_OSS, headers=_as("owner")).json()["data"]
    assert {c["id"]: c["has_active_key"] for c in page["choices"]} == {"qwen-coder": False, "claude": False,
                                                                   "claude-api-opus": False, "claude-api-sonnet": False,
                                                                   "gpt-oss-120b": True, "nemotron-ultra": False}
    rows = {a["agent"]: a for a in page["agents"]}
    assert (rows["A7"]["choice"], rows["A7"]["set_by"], rows["A7"]["reason"]) == ("gpt-oss-120b", "owner", "one-click switch")
    assert {a: r["choice"] for a, r in rows.items() if a != "A7"} == dict.fromkeys(set(ps.AGENTS) - {"A7"})
    (event,) = [e for e in _audit(tmp_path) if e["action"] == "admin.agent.set"]
    assert (event["actor"], event["resource_id"], event["reason"]) == ("owner", "A7", "one-click switch")
    # the provider's answer about the model goes with the save (here the suite's offline stub: not checked)
    assert event["after"] == {"provider": "groq", "model": "openai/gpt-oss-120b", "effort": "medium", "fallback": "",
                              "check": {"ok": None, "said": "not checked: no provider is asked in tests"}}
    assert page["history"][0] == {"agent": "A7", "provider": "groq", "model": "openai/gpt-oss-120b", "by": "owner",
                                  "at": page["history"][0]["at"], "reason": "one-click switch"}
    # a custom model chosen under "More…" is no one-click choice
    custom = client.put("/api/v1/admin/agents/A7", json=GPT_OSS | {"model": "openai/gpt-oss-20b", "reason": "smaller"},
                        headers=_as("owner")).json()["data"]
    assert next(a for a in custom["agents"] if a["agent"] == "A7")["choice"] is None


def _listed(*ids: str, status: int = 200, said: str = ""):
    """GroqCloud's (or any OpenAI-compatible service's) answer to GET /models, faked: no request leaves the test."""
    from modeler_agents import llm

    return lambda self: llm.ModelListing(status, tuple(ids), said)


def test_a_groqcloud_key_test_lists_its_models_and_asks_none(client, monkeypatch):
    """The test reads GroqCloud's list of models (no model is asked, so it costs nothing); here the list is faked. The
    ids it lists become GroqCloud's pick list on the Models page (P21), which a page read asks no provider for."""
    from modeler_agents import llm

    seen: list[tuple[str, str]] = []
    listing = _listed("openai/gpt-oss-120b", "openai/gpt-oss-20b")
    monkeypatch.setattr(llm.OpenAICompatChat, "listing",
                        lambda self: seen.append((self.base_url, self._headers["Authorization"])) or listing(self))
    assert agent_jobs.test_key("groq", {"api_key": FAKE_GROQ}) == (True, "answers; serves openai/gpt-oss-120b",
                                                                   ["openai/gpt-oss-120b", "openai/gpt-oss-20b"])
    assert seen == [("https://api.groq.com/openai/v1", f"Bearer {FAKE_GROQ}")]
    # before any key test, GroqCloud's pick list is its one-click model; after it, the ids its active key listed
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert page["models"]["groq"] == ["openai/gpt-oss-120b"] and page["models"]["litellm"] == ["qwen-coder"]
    assert page["models"]["openai_compat"] == []                              # typed until its key lists some
    key_id = client.post("/api/v1/admin/keys", json={"provider": "groq", "fields": {"api_key": FAKE_GROQ}, "reason": "Groq"},
                         headers=_as("owner")).json()["data"]["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    client.post(f"/api/v1/admin/keys/{key_id}:test", headers=_as("owner"))
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert page["models"]["groq"] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"] and len(seen) == 2

    monkeypatch.setattr(llm.OpenAICompatChat, "listing", _listed("llama"))
    assert agent_jobs.test_key("groq", {"api_key": FAKE_GROQ}) == (
        False, "answers, but openai/gpt-oss-120b is not among its 1 models", ["llama"])
    monkeypatch.setattr(llm.OpenAICompatChat, "listing", _listed())
    ok, message, served = agent_jobs.test_key("groq", {"api_key": FAKE_GROQ})
    assert not ok and "check the key" in message and served == []
    # a refused key is told apart from an empty list, in the provider's words
    monkeypatch.setattr(llm.OpenAICompatChat, "listing", _listed(status=401, said="Invalid API Key"))
    assert agent_jobs.test_key("groq", {"api_key": FAKE_GROQ})[:2] == (
        False, "GroqCloud refused the key (HTTP 401: Invalid API Key)")



def test_another_openai_compatible_service_runs_an_agent_with_its_own_address_key_and_model(client, tmp_path):
    """For a free or cheaper service the owner chooses (Cerebras, NVIDIA's API catalog …): no code change, a key and a
    model on the agent's row."""
    key = "c" * 20
    keys = client.get("/api/v1/admin/keys", headers=_as("owner")).json()["data"]
    (other,) = [p for p in keys["providers"] if p["id"] == "openai_compat"]
    assert [f["name"] for f in other["fields"]] == ["base_url", "api_key"]
    key_id = client.post("/api/v1/admin/keys", json={"provider": "openai_compat", "reason": "free tier",
                                                     "fields": {"base_url": "https://api.example.ai/v1", "api_key": key}},
                         headers=_as("owner")).json()["data"]["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    client.put("/api/v1/admin/agents/A8", json={"provider": "openai_compat", "model": "gpt-oss-120b", "reason": "try it"},
               headers=_as("owner"))
    assert ps.model_env(str(tmp_path), MASTER, "A8") == {
        "MODELER_LLM_PROVIDER": "openai_compat", "OPENAI_COMPAT_BASE": "https://api.example.ai/v1", "OPENAI_COMPAT_KEY": key,
        "MODELER_LLM_MODEL": "gpt-oss-120b"}
    model, problem = agent_jobs.chat_model("A8")
    assert problem is None and (model.provider, model.base_url, model.model) == (
        "openai_compat", "https://api.example.ai/v1", "gpt-oss-120b")
    # the Models page's "More…" form offers it with the model typed: a provider that needs a model, no one-click model
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert {"id": "openai_compat", "label": "Another OpenAI-compatible service", "needs_model": True,
            "has_active_key": True} in page["providers"]
    assert not any(c["provider"] == "openai_compat" for c in page["choices"])
    assert next(a for a in page["agents"] if a["agent"] == "A8")["model"] == "gpt-oss-120b"


def test_an_nvidia_key_runs_an_agent_on_nemotron_ultra_with_one_click(client, tmp_path):
    # the owner, 2026-11-22: NVIDIA's API catalog as a free cloud model; its address is fixed, so only the key is asked
    key_id = client.post("/api/v1/admin/keys", json={"provider": "nvidia", "fields": {"api_key": "nvapi-test-0000"},
                                                      "reason": "NVIDIA trial"}, headers=_as("owner")).json()["data"]["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    page = client.put("/api/v1/admin/agents/A8", json={"provider": "nvidia", "model": "nvidia/nemotron-3-ultra-550b-a55b",
                                                        "reason": "one-click switch"}, headers=_as("owner")).json()["data"]
    assert next(a for a in page["agents"] if a["agent"] == "A8")["choice"] == "nemotron-ultra"
    env = ps.model_env(str(tmp_path), MASTER, "A8")
    assert env == {"MODELER_LLM_PROVIDER": "nvidia", "NVIDIA_API_KEY": "nvapi-test-0000",
                   "MODELER_LLM_MODEL": "nvidia/nemotron-3-ultra-550b-a55b"}
    from modeler_agents.llm import chat_model_from_env

    model = chat_model_from_env(env)
    assert (model.provider, model.base_url) == ("nvidia", "https://integrate.api.nvidia.com/v1")


def test_the_models_every_agent_goes_on_with_are_set_in_order_and_an_agent_then_runs_on_a_chain(client, tmp_path, monkeypatch):
    # the owner, 2026-11-22: "if any model is unavailable, switch at that moment to another, so the task continues"
    from modeler_agents.llm import FallbackChat
    from modeler_api import agent_jobs

    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert page["chain"]["choices"] == [] and "receives the client's files" in page["chain"]["notice"]
    assert all(c["terms"] for c in page["choices"])
    refused = client.put("/api/v1/admin/agent-chain", json={"choices": ["no-such-model"], "reason": "x"}, headers=_as("owner"))
    assert refused.status_code == 409 and "unknown model choice" in refused.json()["detail"]
    for provider, fields in (("groq", {"api_key": FAKE_GROQ}), ("nvidia", {"api_key": "nvapi-test-0000"})):
        key_id = client.post("/api/v1/admin/keys", json={"provider": provider, "fields": fields, "reason": "keys"},
                             headers=_as("owner")).json()["data"]["keys"][0]["id"]
        client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    client.put("/api/v1/admin/agents/A6", json=GPT_OSS, headers=_as("owner"))
    page = client.put("/api/v1/admin/agent-chain", json={"choices": ["nemotron-ultra", "gpt-oss-120b"], "reason": "free tiers"},
                      headers=_as("owner")).json()["data"]
    assert page["chain"]["choices"] == ["nemotron-ultra", "gpt-oss-120b"] and page["chain"]["reason"] == "free tiers"
    (event,) = [e for e in _audit(tmp_path) if e["action"] == "admin.agent.chain"]
    assert event["after"] == {"choices": ["nemotron-ultra", "gpt-oss-120b"]} and event["before"] == {"choices": []}
    model, problem = agent_jobs.chat_model("A6")
    assert problem is None and isinstance(model, FallbackChat)
    assert model.labels == ["groq/openai/gpt-oss-120b", "Nemotron Ultra"]     # its own model is not listed twice
    row = next(a for a in page["agents"] if a["agent"] == "A6")
    assert row["runs_on"]["then"] == ["Nemotron Ultra"]


def test_an_agent_on_the_claude_api_takes_the_console_key_and_its_files_need_the_clients_permission(client):
    """Decisions D1 and D6 (2026-11-24): Anthropic's own Claude API with a Console key, and a cloud service like NVIDIA
    and Groq: a project's client files go to it only with a recorded permission."""
    from modeler_agents.claude import ClaudeAPIChat
    from modeler_project.data_permissions import CLOUD_SERVICES

    assert "anthropic" in CLOUD_SERVICES
    page = client.post("/api/v1/admin/keys", json={"provider": "anthropic", "label": "Console", "reason": "Claude API",
                                                   "fields": {"api_key": FAKE_BEDROCK}}, headers=_as("owner")).json()["data"]
    key_id = page["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    body = {"provider": "anthropic", "model": "claude-opus-5-5", "effort": "medium", "fallback": "claude-sonnet-5-5",
            "reason": "A8 on the Claude API"}
    row = next(r for r in client.put("/api/v1/admin/agents/A8", json=body, headers=_as("owner")).json()["data"]["agents"]
               if r["agent"] == "A8")
    assert (row["provider"], row["model"], row["effort"], row["fallback"]) == ("anthropic", "claude-opus-5-5", "medium",
                                                                               "claude-sonnet-5-5")
    model, problem = agent_jobs.chat_model("A8")
    # a paid model: behind the paid models' meter (`modeler_agents.spend.PaidGuard`), the Claude API client inside it
    assert problem is None and isinstance(model.inner, ClaudeAPIChat) and model.fallback == "claude-sonnet-5-5"


def test_a_preset_puts_every_agent_on_it_with_its_estimated_cost_and_needs_its_keys(client, tmp_path):
    """Plan 2026-11-24 §3: one click for Free, In-house only, Claude demo and Claude all Opus."""
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    presets = {p["id"]: p for p in page["presets"]}
    assert set(presets) == {"free", "in-house", "claude-demo", "claude-opus"}
    assert presets["free"]["usd_per_delivery"] == 0 and presets["claude-demo"]["usd_per_delivery"] > 0
    assert presets["claude-opus"]["usd_per_delivery"] > presets["claude-demo"]["usd_per_delivery"]
    assert presets["claude-demo"]["missing_keys"] == ["anthropic"]
    refused = client.post("/api/v1/admin/agents:preset", json={"preset": "claude-demo", "reason": "demo"}, headers=_as("owner"))
    assert refused.status_code == 409 and "no agent was changed" in refused.json()["detail"]
    key_id = _litellm(client)
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    data = client.post("/api/v1/admin/agents:preset", json={"preset": "in-house", "reason": "client files stay here"},
                       headers=_as("owner")).json()["data"]
    # every agent but the second reader (T79), which a preset leaves as it is: a second model is chosen on purpose
    assert {(a["provider"], a["model"]) for a in data["agents"] if a["agent"] != "reader_second"} == {("litellm", "qwen-coder")}
    assert next((a["provider"], a["model"]) for a in data["agents"] if a["agent"] == "reader_second") == ("environment", "")
    assert next(p for p in data["presets"] if p["id"] == "in-house")["current"]
    assert all(h["reason"].startswith("preset In-house only") for h in data["history"][:len(ps.PRESET_AGENTS)])
    assert client.post("/api/v1/admin/agents:preset", json={"preset": "nope", "reason": "x"},
                       headers=_as("owner")).status_code == 404


def test_a_bedrock_id_saved_for_the_claude_api_is_stored_and_sent_as_the_claude_apis_own(client, tmp_path):
    """The owner's server, 2026-11-28: the console offered Bedrock's ids for the Claude API too, "anthropic.claude-sonnet-
    5-5" was saved for it, and every call (A1, A2, the Data room) answered 404 "model not found". Each Claude provider now
    has its own ids on the page, a setting is stored in its provider's form, and one stored before is sent in it."""
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert page["claude_api_models"] == ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
    assert all(m.startswith("anthropic.") for m in page["claude_models"])
    # each provider's pick list (P21): Claude's ids in each provider's own form
    assert page["models"]["anthropic"] == page["claude_api_models"] and page["models"]["bedrock"] == page["claude_models"]
    # the Claude API's narrowed to those its active key's last test listed
    keys = ps.KeyStore(str(tmp_path), MASTER)
    record = keys.add("anthropic", "Console", {"api_key": FAKE_BEDROCK}, by="u")
    keys.activate(record["id"])
    keys.record_test(record["id"], True, "answers", ["claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-4-8"])
    page = client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]
    assert page["models"]["anthropic"] == ["claude-sonnet-5-5", "claude-haiku-5-5"]
    # stored in the Claude API's form whatever form it was given in (the API needs no key to store a setting)
    stored = ps.AgentSettings(str(tmp_path)).set("A6", "anthropic", "anthropic.claude-sonnet-5-5", by="u", reason="r",
                                                 fallback="anthropic.claude-haiku-5-5")
    assert (stored["model"], stored["fallback"]) == ("claude-sonnet-5-5", "claude-haiku-5-5")
    # a bare id saved for Bedrock takes Bedrock's prefix
    assert ps.AgentSettings(str(tmp_path)).set("A7", "bedrock", "claude-opus-5-5", by="u", reason="r")["model"] == \
        "anthropic.claude-opus-5-5"
    # the two forms of one model are one model: refused as its own fallback
    with pytest.raises(ps.SettingsError, match="must differ"):
        ps.AgentSettings(str(tmp_path)).set("A6", "anthropic", "claude-sonnet-5-5", by="u", reason="r",
                                            fallback="anthropic.claude-sonnet-5-5")


def test_a_setting_saved_in_the_other_form_before_the_fix_is_read_in_its_providers_form(tmp_path):
    """A setting stored before 2026-11-28 keeps its Bedrock-form id on disk ("anthropic.claude-sonnet-5-5" for the Claude
    API). Read raw, the chain did not see it was the agent's own model and retried a failure on it, and the console
    matched no one-click choice. It is read in its provider's form; the record on disk and its history stay as written."""
    root = str(tmp_path)
    store = ps.AgentSettings(root)
    store.path.parent.mkdir(parents=True, exist_ok=True)
    legacy = {"provider": "anthropic", "model": "anthropic.claude-sonnet-5-5", "effort": "", "fallback": "anthropic.claude-opus-5-5",
              "by": "u", "at": "2026-11-27T10:00:00+00:00", "reason": "r"}
    store.path.write_text(json.dumps({"current": {"A1": legacy}, "history": [{"agent": "A1", "before": None, **legacy}]}))
    assert (store.current("A1")["model"], store.current("A1")["fallback"]) == ("claude-sonnet-5-5", "claude-opus-5-5")
    assert json.loads(store.path.read_text())["current"]["A1"]["model"] == "anthropic.claude-sonnet-5-5"   # as written
    ps.set_chain(root, ["claude-api-sonnet", "claude-api-opus"], by="u", reason="r")
    keys = ps.KeyStore(root, MASTER)
    keys.activate(keys.add("anthropic", "x", {"api_key": "k" * 12}, by="u")["id"])
    labels = [label for label, _env in ps.chain_envs(root, MASTER, "A1")]
    assert labels == ["Claude Opus 5.5 (Claude API)"]          # the agent's own Sonnet, in either form, is not retried


def _anthropic_key(client: TestClient) -> None:
    key_id = client.post("/api/v1/admin/keys", json={"provider": "anthropic", "label": "Console", "reason": "Claude API",
                                                      "fields": {"api_key": FAKE_BEDROCK}}, headers=_as("owner")).json()["data"]
    client.post(f"/api/v1/admin/keys/{key_id['keys'][0]['id']}:activate", json={"reason": "in use"}, headers=_as("owner"))


NOT_FOUND = "the Claude API does not serve 'claude-sonnet-5-55' to this key: model: claude-sonnet-5-55"


def test_a_misspelled_model_id_is_refused_with_the_providers_answer_and_nothing_is_stored(client, tmp_path, monkeypatch):
    """The audit, 2026-11-28 (LLM-02): 'claude-sonnet-5-55', 'claude-sonet-5-5', 'claude-3-opus-20240229' and 'gpt-4o' were
    each saved with no error, and every call then failed. The provider is asked first (here its 404 is faked: no
    network); an id it does not serve is refused in its words, nothing is stored, audited or resumed."""
    _anthropic_key(client)
    asked: list[tuple[str, str]] = []

    def provider(name: str, model: str, fields: dict) -> tuple[bool | None, str]:
        asked.append((name, model))
        return (True, f"the Claude API serves {model}") if model == "claude-sonnet-5-5" else (False, NOT_FOUND)

    monkeypatch.setattr(agent_jobs, "check_model", provider)
    body = {"provider": "anthropic", "model": "claude-sonnet-5-55", "reason": "A1 on Sonnet"}
    refused = client.put("/api/v1/admin/agents/A1", json=body, headers=_as("owner"))
    assert refused.status_code == 409 and refused.json()["detail"] == f"{NOT_FOUND}; nothing was changed"
    assert asked == [("anthropic", "claude-sonnet-5-55")]
    stored = ps.AgentSettings(str(tmp_path))
    assert stored.doc()["current"] == {} and stored.doc()["history"] == [] and stored.checks() == {}
    assert not [e for e in _audit(tmp_path) if e["action"] == "admin.agent.set"]
    # every agent at once, and a fallback the provider does not serve: refused the same, nothing changed
    every = client.put("/api/v1/admin/agents", json=body, headers=_as("owner"))
    assert every.status_code == 409 and NOT_FOUND in every.json()["detail"]
    fallback = client.put("/api/v1/admin/agents/A1", json=body | {"model": "claude-sonnet-5-5",
                                                                    "fallback": "claude-sonnet-5-55"}, headers=_as("owner"))
    assert fallback.status_code == 409 and "the fallback: " + NOT_FOUND in fallback.json()["detail"]
    assert stored.doc()["current"] == {}

    # an id it serves is saved, with its answer as the row's status and in the save's audit event
    page = client.put("/api/v1/admin/agents/A1", json=body | {"model": "claude-sonnet-5-5"}, headers=_as("owner")).json()["data"]
    row = page["agents"][0]
    assert row["check"] == {"ok": True, "said": "the Claude API serves claude-sonnet-5-5", "model": "claude-sonnet-5-5",
                            "at": row["check"]["at"]}
    (event,) = [e for e in _audit(tmp_path) if e["action"] == "admin.agent.set"]
    assert event["after"]["check"] == {"ok": True, "said": "the Claude API serves claude-sonnet-5-5"}
    # the check is kept apart from the setting's history: a check is not a change
    assert [h["agent"] for h in stored.doc()["history"]] == ["A1"] and stored.checks()["A1"]["by"] == "owner"


def test_a_provider_that_cannot_be_asked_leaves_the_setting_saved_and_not_checked(client, tmp_path, monkeypatch):
    """A hurried switch is never blocked: no active key, or no answer from the provider, saves the setting and says
    "not checked: …" as its status."""
    page = client.put("/api/v1/admin/agents/A2", json={"provider": "anthropic", "model": "claude-opus-5-5", "reason": "x"},
                      headers=_as("owner")).json()["data"]
    row = next(a for a in page["agents"] if a["agent"] == "A2")
    assert row["model"] == "claude-opus-5-5"
    assert (row["check"]["ok"], row["check"]["said"]) == (
        None, "not checked: Claude API (Anthropic Console key) has no active key (Keys)")
    _anthropic_key(client)
    monkeypatch.setattr(agent_jobs, "check_model",
                        lambda p, m, f: (None, "not checked: the Claude API could not be reached from the server"))
    page = client.put("/api/v1/admin/agents/A2", json={"provider": "anthropic", "model": "claude-haiku-5-5", "reason": "y"},
                      headers=_as("owner")).json()["data"]
    row = next(a for a in page["agents"] if a["agent"] == "A2")
    assert row["model"] == "claude-haiku-5-5" and row["check"]["ok"] is None and "could not be reached" in row["check"]["said"]
    # a setting changed by hand since its check (here on disk) shows no status: the check was about another model
    store = ps.AgentSettings(str(tmp_path))
    store.set("A2", "anthropic", "claude-opus-5-5", by="u", reason="r")
    assert next(a for a in client.get("/api/v1/admin/agents", headers=_as("owner")).json()["data"]["agents"]
                if a["agent"] == "A2")["check"] is None


def test_test_asks_the_provider_again_and_shows_its_answer_as_the_rows_status(client, tmp_path, monkeypatch):
    _anthropic_key(client)
    client.put("/api/v1/admin/agents/A8", json={"provider": "anthropic", "model": "claude-opus-5-5",
                                                "fallback": "claude-sonnet-5-5", "reason": "A8 on Opus"}, headers=_as("owner"))
    asked: list[str] = []
    answers = {"claude-opus-5-5": (True, "the Claude API serves claude-opus-5-5"),
               "claude-sonnet-5-5": (False, "the Claude API does not serve 'claude-sonnet-5-5' to this key: model: x")}
    monkeypatch.setattr(agent_jobs, "check_model", lambda p, m, f: asked.append(m) or answers[m])
    # the console's role, no step-up: a test changes no setting
    tested = client.post("/api/v1/admin/agents/A8:test", headers=_as("owner-stale"))
    assert tested.status_code == 200, tested.text
    row = next(a for a in tested.json()["data"]["agents"] if a["agent"] == "A8")
    assert asked == ["claude-opus-5-5", "claude-sonnet-5-5"] and row["check"]["ok"] is False
    assert row["check"]["said"] == ("the Claude API serves claude-opus-5-5; the fallback: the Claude API does not serve "
                                    "'claude-sonnet-5-5' to this key: model: x")
    assert (row["model"], row["fallback"]) == ("claude-opus-5-5", "claude-sonnet-5-5")        # nothing changed
    assert [e["action"] for e in _audit(tmp_path)].count("admin.agent.set") == 1               # and nothing audited
    assert client.post("/api/v1/admin/agents/A8:test", headers=_as("ana")).status_code == 403
    assert client.post("/api/v1/admin/agents/A11:test", headers=_as("owner")).status_code == 404
    environment = client.post("/api/v1/admin/agents/A1:test", headers=_as("owner"))
    assert environment.status_code == 409 and "server's own configuration" in environment.json()["detail"]


def test_each_provider_is_asked_for_the_exact_saved_id_in_its_own_words(offline_model_check, monkeypatch):
    """`agent_jobs.check_model` (the seam; P21): the Claude API's Models API, Bedrock's one minimal message, the id in
    an OpenAI-compatible provider's list. Every provider is faked: no request leaves the test."""
    from modeler_agents import claude, llm

    check = offline_model_check
    asked: list[tuple] = []
    monkeypatch.setattr(claude, "check_model", lambda key, model: asked.append(("anthropic", key, model)) or (
        False, f"the Claude API does not serve {model!r} to this key: model: {model}"))
    assert check("anthropic", "claude-sonet-5-5", {"api_key": FAKE_BEDROCK}) == (
        False, "the Claude API does not serve 'claude-sonet-5-5' to this key: model: claude-sonet-5-5")
    monkeypatch.setattr(claude, "check_bedrock_model", lambda model, **kw: asked.append(("bedrock", model, kw["region"])) or (
        True, f"Amazon Bedrock serves {model}"))
    assert check("bedrock", "anthropic.claude-opus-5-5", {"aws_region": "ap-south-1", "api_key": FAKE_BEDROCK})[0] is True
    assert asked == [("anthropic", FAKE_BEDROCK, "claude-sonet-5-5"), ("bedrock", "anthropic.claude-opus-5-5", "ap-south-1")]

    monkeypatch.setattr(llm.OpenAICompatChat, "listing", _listed("openai/gpt-oss-120b", "openai/gpt-oss-20b"))
    assert check("groq", "openai/gpt-oss-120b", {"api_key": FAKE_GROQ}) == (
        True, "GroqCloud serves openai/gpt-oss-120b (one of the 2 models it lists)")
    assert check("groq", "gpt-4o", {"api_key": FAKE_GROQ}) == (
        False, "GroqCloud does not serve 'gpt-4o': it lists 2 models (openai/gpt-oss-120b, openai/gpt-oss-20b)")
    # a refused key and no answer are "not checked", which never refuses a save
    monkeypatch.setattr(llm.OpenAICompatChat, "listing", _listed(status=401, said="Invalid API Key"))
    assert check("nvidia", "nvidia/nemotron-3-ultra-550b-a55b", {"api_key": "nvapi-test-0000"}) == (
        None, "not checked: NVIDIA's API catalog refused the key (HTTP 401: Invalid API Key)")
    monkeypatch.setattr(llm.OpenAICompatChat, "listing", _listed(status=None, said="cannot reach http://h/v1 (ConnectError)"))
    ok, said = check("litellm", "qwen-coder", {"base_url": "http://h/v1", "key": SECRET})
    assert ok is None and said == "not checked: no list of models from http://h/v1 (cannot reach http://h/v1 (ConnectError))"
    assert SECRET not in said

    def broken(self):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(llm.OpenAICompatChat, "listing", broken)
    assert check("openai_compat", "m", {"base_url": "http://h/v1", "api_key": "k"}) == (None, "not checked: RuntimeError: unexpected")


@pytest.mark.req("F-404")
def test_a_setting_stored_in_the_other_form_is_rewritten_once_audited_and_a_second_run_changes_nothing(tmp_path, api_settings):
    """LLM-09 (P21): settings saved before 2026-11-28 keep "anthropic.claude-…" for the Claude API on disk. The operator's
    one-time rewrite writes each in its provider's form, with a history row and one audit event per agent naming the
    before, the after, who ran it and why; the original rows stay as written, and a second run finds nothing."""
    from modeler_api import settings_rewrite

    settings = api_settings(read_root=str(tmp_path), master_key=MASTER)
    store = ps.AgentSettings(str(tmp_path))
    store.path.parent.mkdir(parents=True, exist_ok=True)
    legacy = {"provider": "anthropic", "model": "anthropic.claude-sonnet-5-5", "effort": "", "fallback": "anthropic.claude-opus-5-5",
              "by": "u", "at": "2026-11-27T10:00:00+00:00", "reason": "r"}
    bedrock = {"provider": "bedrock", "model": "claude-haiku-5-5", "effort": "", "fallback": "", "by": "v",
               "at": "2026-11-26T10:00:00+00:00", "reason": "s"}
    fine = {"provider": "groq", "model": "openai/gpt-oss-120b", "effort": "medium", "fallback": "", "by": "w",
            "at": "2026-11-25T10:00:00+00:00", "reason": "t"}
    history = [{"agent": "A1", "before": None, **legacy}, {"agent": "A7", "before": None, **bedrock},
               {"agent": "A8", "before": None, **fine}]
    store.path.write_text(json.dumps({"current": {"A1": legacy, "A7": bedrock, "A8": fine}, "history": history}))

    told = settings_rewrite.rewrite(settings, by="ops:ana", reason="LLM-09: settings saved before the 2026-11-28 fix")
    assert "A1, A7" in told and "_platform" in told
    doc = json.loads(store.path.read_text())
    assert (doc["current"]["A1"]["model"], doc["current"]["A1"]["fallback"]) == ("claude-sonnet-5-5", "claude-opus-5-5")
    assert doc["current"]["A7"]["model"] == "anthropic.claude-haiku-5-5" and doc["current"]["A8"] == fine
    # the setting keeps who made it, when and why; the history keeps its rows as written, and says the rewrite
    assert {k: doc["current"]["A1"][k] for k in ("by", "at", "reason")} == {"by": "u", "at": legacy["at"], "reason": "r"}
    assert doc["history"][:3] == history
    rows = doc["history"][3:]
    assert [(r["agent"], r["by"], r["rewrite"], r["model"]) for r in rows] == [
        ("A1", "ops:ana", True, "claude-sonnet-5-5"), ("A7", "ops:ana", True, "anthropic.claude-haiku-5-5")]
    assert rows[0]["before"] == legacy
    events = [json.loads(line)["event"] for line in (tmp_path / "_platform" / "audit.jsonl").read_text().splitlines()]
    assert [(e["action"], e["resource_id"], e["actor"]) for e in events] == [
        ("admin.agent.rewrite", "A1", "ops:ana"), ("admin.agent.rewrite", "A7", "ops:ana")]
    assert events[0]["before"] == {"provider": "anthropic", "model": "anthropic.claude-sonnet-5-5", "effort": "",
                                   "fallback": "anthropic.claude-opus-5-5"}
    assert events[0]["after"] == {"provider": "anthropic", "model": "claude-sonnet-5-5", "effort": "", "fallback": "claude-opus-5-5"}
    assert events[0]["reason"] == "LLM-09: settings saved before the 2026-11-28 fix"

    again = settings_rewrite.rewrite(settings, by="ops:ana", reason="again")
    assert again.startswith("nothing to rewrite") and json.loads(store.path.read_text()) == doc
    assert len((tmp_path / "_platform" / "audit.jsonl").read_text().splitlines()) == 2
    assert settings_rewrite.main(["--by", "ops:ana", "--reason", "a third time"]) == 0
    with pytest.raises(ps.SettingsError, match="say why"):
        store.rewrite_served(by="ops:ana", reason=" ")


def test_a_key_a_provider_echoes_never_reaches_the_audit_trail_a_page_or_the_settings(client, tmp_path, monkeypatch,
                                                                                         offline_model_check):
    """The review of P21: a gateway behind "another OpenAI-compatible service" that answers 401 with the token it
    received put the key into the save's audit event (hash-chained, mirrored, never removed), agents.json and the
    Models page. The key's opened fields are replaced by their last 4 characters first (here the gateway is faked)."""
    from modeler_agents import llm

    echoed = "e" * 20 + "wxyz"                 # a made-up key, built so the secret scan does not read it as one
    monkeypatch.setattr(llm.OpenAICompatChat, "listing",
                        lambda self: llm.ModelListing(401, (), f"invalid token {self._headers['Authorization'][7:]}"))
    ok, said = offline_model_check("openai_compat", "m", {"base_url": "http://gateway/v1", "api_key": echoed})
    assert ok is None and echoed not in said and said.endswith("invalid token …wxyz)")
    ok, message, _served = agent_jobs.test_key("openai_compat", {"base_url": "http://gateway/v1", "api_key": echoed})
    assert not ok and echoed not in message and "…wxyz" in message
    # through the console: the key's Test, a save's check and its audit event hold none of it
    monkeypatch.setattr(agent_jobs, "check_model", offline_model_check)
    key_id = client.post("/api/v1/admin/keys", json={"provider": "openai_compat", "reason": "gateway", "fields": {
        "base_url": "http://gateway/v1", "api_key": echoed}}, headers=_as("owner")).json()["data"]["keys"][0]["id"]
    client.post(f"/api/v1/admin/keys/{key_id}:activate", json={"reason": "in use"}, headers=_as("owner"))
    client.post(f"/api/v1/admin/keys/{key_id}:test", headers=_as("owner"))
    page = client.put("/api/v1/admin/agents/A2", json={"provider": "openai_compat", "model": "m", "reason": "gateway"},
                      headers=_as("owner"))
    assert page.status_code == 200, page.text
    assert echoed not in page.text and "…wxyz" in page.text
    for path in (tmp_path / "_platform" / "agents.json", tmp_path / "_platform" / "keys.json",
                 tmp_path / "platform" / "audit.jsonl"):
        assert echoed not in path.read_text(encoding="utf-8"), path
    # a provider's text cut in the middle of the key keeps none of it either
    assert ps.redacted(f"said: {echoed[:20]}", "openai_compat", {"api_key": echoed}) == "said: …"
    assert ps.redacted("no key here", "openai_compat", {"api_key": echoed}) == "no key here"


def test_a_key_test_keeps_every_model_id_a_large_catalog_lists(tmp_path):
    """The review of P21: a key's Test kept the first 300 ids (sorted), so on a catalog such as OpenRouter's the ids late
    in the alphabet could not be picked on the Models page, though the provider serves them."""
    keys = ps.KeyStore(str(tmp_path), MASTER)
    key_id = keys.add("openai_compat", "OpenRouter", {"base_url": "https://openrouter.example/v1", "api_key": "k" * 12},
                      by="u")["id"]
    catalog = sorted([f"a-ai/model-{i:03d}" for i in range(250)] + [f"x-ai/model-{i:03d}" for i in range(100)])
    keys.record_test(key_id, True, "answers; serves 350 models", catalog)
    assert next(r for r in keys.records() if r["id"] == key_id)["served"] == catalog
    assert "x-ai/model-099" in next(r for r in keys.records() if r["id"] == key_id)["served"]


@pytest.mark.req("F-404")
def test_the_rewrite_audits_before_it_writes_so_a_failed_audit_leaves_the_settings_for_a_second_run(tmp_path, api_settings,
                                                                                                    monkeypatch):
    """The review of P21: the rewrite wrote agents.json first and audited after, so with the audit database's mirror down
    the change was kept without its event, and a second run found nothing to rewrite: the event was lost for good. The
    events are written first now: a refused audit leaves the settings as they were, and a second run does both."""
    from modeler_api import settings_rewrite

    settings = api_settings(read_root=str(tmp_path), master_key=MASTER)
    store = ps.AgentSettings(str(tmp_path))
    store.path.parent.mkdir(parents=True, exist_ok=True)
    legacy = {"provider": "anthropic", "model": "anthropic.claude-sonnet-5-5", "effort": "", "fallback": "", "by": "u",
              "at": "2026-11-27T10:00:00+00:00", "reason": "r"}
    store.path.write_text(json.dumps({"current": {"A6": legacy}, "history": [{"agent": "A6", "before": None, **legacy}]}))
    before = store.path.read_text()

    def down(_event):
        raise ConnectionError("the audit database does not answer")

    monkeypatch.setattr(settings_rewrite, "audit_mirror", lambda _settings: down)
    with pytest.raises(settings_rewrite.RewriteError, match="no setting was rewritten"):
        settings_rewrite.rewrite(settings, by="ops:ana", reason="LLM-09")
    assert store.path.read_text() == before                                       # nothing written
    assert settings_rewrite.main(["--by", "ops:ana", "--reason", "LLM-09"]) == 1    # the CLI says so, no traceback
    # the database answers again: the second run rewrites and audits
    monkeypatch.setattr(settings_rewrite, "audit_mirror", lambda _settings: None)
    told = settings_rewrite.rewrite(settings, by="ops:ana", reason="LLM-09")
    assert told.startswith("rewrote A6")
    assert json.loads(store.path.read_text())["current"]["A6"]["model"] == "claude-sonnet-5-5"
    events = [json.loads(line)["event"] for line in (tmp_path / "_platform" / "audit.jsonl").read_text().splitlines()]
    assert [(e["action"], e["resource_id"]) for e in events] == [("admin.agent.rewrite", "A6")]
