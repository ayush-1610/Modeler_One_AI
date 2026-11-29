"""Claude on Anthropic's own API with a Console key (`modeler_agents.claude.ClaudeAPIChat`, decision D1 of
docs/plans/2026-11-24-data-story-next-phase.md): the real SDK client against a stand-in HTTP transport, so what is
checked is the request the Claude API would receive. Made-up answers; no network, no spend."""

from __future__ import annotations

import json

import httpx2
import pytest
from anthropic import Anthropic

from modeler_agents.claude import SERVER_FALLBACK_BETA, ClaudeAPIChat, check_api_key, check_model
from modeler_agents.llm import LLMConfigError, chat_model_from_env
from modeler_agents.run import LLMUnavailableError

pytestmark = pytest.mark.req("T-20")

TEST_CREDENTIAL = "t" * 12                # a made-up credential


def _message(model: str = "claude-opus-5-5") -> dict:
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": model,
            "content": [{"type": "text", "text": "ready"}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5, "cache_creation_input_tokens": 3,
                      "cache_read_input_tokens": 7}}


class ClaudeAPI:
    """A stand-in for the Claude API: answers each request with the next answer, and keeps the requests."""

    def __init__(self, answers: list[tuple[int, dict]]):
        self.answers = list(answers)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        status, body = self.answers.pop(0)
        return httpx2.Response(status, json=body)

    def client(self) -> Anthropic:
        return Anthropic(api_key=TEST_CREDENTIAL, max_retries=0,
                         http_client=httpx2.Client(transport=httpx2.MockTransport(self)))

    def body(self, i: int) -> dict:
        return json.loads(self.requests[i].content)


def test_a_request_is_cached_with_its_effort_and_a_server_side_fallback_on_a_refusal():
    api = ClaudeAPI([(200, _message()), (200, _message())])
    chat = ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, effort="medium", client=api.client())
    result = chat.complete([{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Say ready."}], [])
    body = api.body(0)
    assert body["model"] == "claude-opus-5-5" and body["output_config"] == {"effort": "medium"}
    assert body["cache_control"] == {"type": "ephemeral"} and body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["fallbacks"] == "default"                                     # Anthropic's own, by refusal category
    assert SERVER_FALLBACK_BETA in api.requests[0].headers["anthropic-beta"]
    assert result.content == "ready" and result.usage["cache_read_input_tokens"] == 7
    # the admin console's fallback is never named to the server: an explicit list may name only the model's own
    # `allowed_fallback_models` (Opus 5.5: Opus 5 or Opus 4.8), and the presets' Opus-to-Sonnet pair answered 400
    named = ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, fallback="claude-sonnet-5-5", client=api.client())
    named.complete([{"role": "user", "content": "Say ready."}], [])
    assert api.body(1)["fallbacks"] == "default"


def test_haiku_is_sent_no_server_side_fallback_which_it_does_not_have():
    """Claude Haiku 5.5 has no server-side fallback: a list of fallback models is a 400, so neither the list nor its
    beta is sent; an overloaded Opus handing over to Haiku sends Haiku none either."""
    api = ClaudeAPI([(200, _message("claude-haiku-5-5"))])
    ClaudeAPIChat(model="claude-haiku-5-5", api_key=TEST_CREDENTIAL, client=api.client()).complete(
        [{"role": "user", "content": "x"}], [])
    assert "fallbacks" not in api.body(0)
    assert SERVER_FALLBACK_BETA not in api.requests[0].headers.get("anthropic-beta", "")
    busy = ClaudeAPI([(529, {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}),
                      (200, _message("claude-haiku-5-5"))])
    chat = ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, fallback="claude-haiku-5-5", client=busy.client())
    chat.complete([{"role": "user", "content": "x"}], [])
    assert busy.body(0)["fallbacks"] == "default" and "fallbacks" not in busy.body(1)


def test_a_model_not_served_and_a_refused_key_are_told_apart_by_kind_and_name_the_model_that_was_asked():
    """The owner's 404 (2026-11-28) was read as a passing server failure: the Data room paused for the clock and said
    "its service did not answer". The error now carries what failed (`kind`), and the model it names is the one asked:
    the fallback's own when the fallback was the one that answered 404."""
    from modeler_agents.llm import failure_kind

    missing = {"type": "error", "error": {"type": "not_found_error", "message": "model: claude-sonnet-5"}}
    api = ClaudeAPI([(404, missing)])
    with pytest.raises(LLMUnavailableError) as raised:
        ClaudeAPIChat(model="claude-sonnet-5", api_key=TEST_CREDENTIAL, client=api.client()).complete(
            [{"role": "user", "content": "x"}], [])
    assert failure_kind(raised.value) == "model" and "'claude-sonnet-5'" in str(raised.value)
    busy = ClaudeAPI([(529, {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}), (404, missing)])
    with pytest.raises(LLMUnavailableError, match="does not serve the model 'claude-sonnet-5'"):
        ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, fallback="claude-sonnet-5",
                      client=busy.client()).complete([{"role": "user", "content": "x"}], [])
    refused = ClaudeAPI([(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})])
    with pytest.raises(LLMUnavailableError) as raised:
        ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, client=refused.client()).complete(
            [{"role": "user", "content": "x"}], [])
    assert failure_kind(raised.value) == "key"


def test_a_refused_key_says_where_to_look_and_an_overloaded_model_hands_over_to_the_fallback_once():
    api = ClaudeAPI([(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})])
    with pytest.raises(LLMUnavailableError, match="refused the key.*admin console"):
        ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, client=api.client()).complete(
            [{"role": "user", "content": "x"}], [])
    busy = ClaudeAPI([(529, {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}),
                      (200, _message("claude-sonnet-5-5"))])
    chat = ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, fallback="claude-sonnet-5-5", client=busy.client())
    assert chat.complete([{"role": "user", "content": "x"}], []).model == "claude-sonnet-5-5"
    assert [busy.body(i)["model"] for i in range(2)] == ["claude-opus-5-5", "claude-sonnet-5-5"]


def test_the_claude_api_is_configured_by_name_and_says_what_is_missing():
    with pytest.raises(LLMConfigError, match="ANTHROPIC_API_KEY"):
        chat_model_from_env({"MODELER_LLM_PROVIDER": "anthropic", "MODELER_LLM_MODEL": "claude-opus-5-5"})
    with pytest.raises(LLMConfigError, match="MODELER_LLM_MODEL"):
        chat_model_from_env({"MODELER_LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": TEST_CREDENTIAL})
    chat = chat_model_from_env({"MODELER_LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": TEST_CREDENTIAL,
                                "MODELER_LLM_MODEL": "claude-sonnet-5-5", "MODELER_LLM_EFFORT": "low",
                                "MODELER_LLM_FALLBACK": "claude-haiku-5-5"})
    assert isinstance(chat, ClaudeAPIChat) and chat.provider == "anthropic"
    assert (chat.model, chat.effort, chat.fallback) == ("claude-sonnet-5-5", "low", "claude-haiku-5-5")


def test_a_key_is_checked_for_free_by_the_list_of_models_it_may_use():
    listing = {"data": [{"type": "model", "id": m, "display_name": m, "created_at": "2026-10-01T00:00:00Z"}
                        for m in ("claude-opus-5-5", "claude-sonnet-5-5")], "has_more": False,
               "first_id": "claude-opus-5-5", "last_id": "claude-sonnet-5-5"}
    ok, said, served = check_api_key(TEST_CREDENTIAL, client=ClaudeAPI([(200, listing)]).client())
    assert ok and "claude-opus-5-5" in said and served == ["claude-opus-5-5", "claude-sonnet-5-5"]
    refused = ClaudeAPI([(401, {"type": "error", "error": {"type": "authentication_error", "message": "bad key"}})])
    ok, said, served = check_api_key(TEST_CREDENTIAL, client=refused.client())
    assert not ok and "refused the key" in said and served == []
    # a key that may use none of the three Claude models fails: every agent on it would answer 404 (LLM-02)
    other = {**listing, "data": [{"type": "model", "id": "claude-opus-4-8", "display_name": "x",
                                  "created_at": "2026-10-01T00:00:00Z"}]}
    ok, said, served = check_api_key(TEST_CREDENTIAL, client=ClaudeAPI([(200, other)]).client())
    assert not ok and "none of claude-opus-5-5" in said and served == ["claude-opus-4-8"]


def _info(model: str) -> dict:
    return {"type": "model", "id": model, "display_name": "Claude Sonnet 5.5", "created_at": "2026-10-01T00:00:00Z",
            "max_input_tokens": 1_000_000, "max_tokens": 128_000}


def test_a_model_id_is_checked_for_free_by_the_models_api_in_the_apis_own_words():
    """P21 (the audit's LLM-02): 'claude-sonnet-5-55' was saved unchecked and every call answered 404. The Models API is
    asked for the exact id (GET /v1/models/{id}: no message, no token): served, not served in its words, or not checked
    when the key is refused (the save is not refused for that)."""
    api = ClaudeAPI([(200, _info("claude-sonnet-5-5"))])
    assert check_model(TEST_CREDENTIAL, "claude-sonnet-5-5", client=api.client()) == (
        True, "the Claude API serves claude-sonnet-5-5 (Claude Sonnet 5.5)")
    assert api.requests[0].method == "GET" and api.requests[0].url.path == "/v1/models/claude-sonnet-5-5"
    alias = ClaudeAPI([(200, _info("claude-sonnet-5-5-20261101"))])
    assert check_model(TEST_CREDENTIAL, "claude-sonnet-5-5", client=alias.client())[1] == (
        "the Claude API serves claude-sonnet-5-5 as claude-sonnet-5-5-20261101 (Claude Sonnet 5.5)")
    missing = ClaudeAPI([(404, {"type": "error", "error": {"type": "not_found_error", "message": "model: claude-sonnet-5-55"}})])
    assert check_model(TEST_CREDENTIAL, "claude-sonnet-5-55", client=missing.client()) == (
        False, "the Claude API does not serve 'claude-sonnet-5-55' to this key: model: claude-sonnet-5-55")
    refused = ClaudeAPI([(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})])
    ok, said = check_model(TEST_CREDENTIAL, "claude-sonnet-5-5", client=refused.client())
    assert ok is None and "refused the key (401)" in said and TEST_CREDENTIAL not in said


def test_a_400_is_a_request_refused_as_the_model_is_set_up_and_a_prompt_too_long_is_shortened():
    """P21 (the audit's LLM-04): a Claude 400 fell into the generic branch ("answered HTTP 400", kind "server"), paused as a
    passing outage and was retried by the clock. It is a setup problem now (kind "request"); "prompt is too long" stays a
    request the tool loop shortens."""
    from modeler_agents.llm import ContextExceeded, failure_kind

    bad = ClaudeAPI([(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                        "message": "fallbacks: claude-sonnet-5-5 is not allowed"}})])
    with pytest.raises(LLMUnavailableError) as raised:
        ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, client=bad.client()).complete(
            [{"role": "user", "content": "x"}], [])
    assert failure_kind(raised.value) == "request" and "refused the request (400)" in str(raised.value)
    assert "admin console (Models)" in str(raised.value)
    long = ClaudeAPI([(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                         "message": "prompt is too long: 210000 tokens > 200000 maximum"}})])
    with pytest.raises(ContextExceeded):
        ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, client=long.client()).complete(
            [{"role": "user", "content": "x"}], [])


def test_a_claude_model_id_is_sent_in_the_form_its_provider_serves():
    """The owner's server, 2026-11-28: a Bedrock id ("anthropic.claude-sonnet-5-5") saved for the Claude API answered 404
    on every call. Each Claude connection sends its model and fallback in its own provider's form."""
    from modeler_agents.claude import model_for

    assert model_for("anthropic", "anthropic.claude-sonnet-5-5") == "claude-sonnet-5-5"
    assert model_for("anthropic", "us.anthropic.claude-opus-5-5") == "claude-opus-5-5"     # an inference profile
    assert model_for("anthropic", "claude-haiku-5-5") == "claude-haiku-5-5"
    assert model_for("bedrock", "claude-opus-5-5") == "anthropic.claude-opus-5-5"
    assert model_for("bedrock", "us.anthropic.claude-opus-5-5") == "us.anthropic.claude-opus-5-5"
    assert model_for("groq", "openai/gpt-oss-120b") == "openai/gpt-oss-120b"
    chat = chat_model_from_env({"MODELER_LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": TEST_CREDENTIAL,
                                "MODELER_LLM_MODEL": "anthropic.claude-sonnet-5-5",
                                "MODELER_LLM_FALLBACK": "anthropic.claude-haiku-5-5"})
    assert (chat.model, chat.fallback) == ("claude-sonnet-5-5", "claude-haiku-5-5")


@pytest.mark.parametrize(("status", "message"), [
    (400, "You have reached your specified workspace API usage limits. You will regain access on 2026-12-01 at 00:00 UTC."),
    (400, "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade."),
    (402, "Payment required"),
])
def test_a_spent_workspace_limit_or_credit_is_its_own_kind_not_the_model(status, message):
    """The review of P21: the Claude API answers 400 when the Console workspace's spend limit (D1) is reached or its
    credit is spent, and every such 400 read "check the agent's model" (kind "request"). It is kind "quota" now, naming
    the workspace's limit or credit; the run still waits for an administrator."""
    from modeler_agents.llm import failure_kind

    body = {"type": "error", "error": {"type": "invalid_request_error" if status == 400 else "billing_error",
                                       "message": message}}
    with pytest.raises(LLMUnavailableError) as raised:
        ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, client=ClaudeAPI([(status, body)]).client()).complete(
            [{"role": "user", "content": "x"}], [])
    assert failure_kind(raised.value) == "quota"
    assert "Console workspace's spend limit or credit" in str(raised.value) and message in str(raised.value)


def test_a_refusal_is_its_own_kind_never_a_server_that_did_not_answer():
    """The review of P21: Claude's refusal (stop_reason "refusal") had no kind and read as "server" on Start ("could not
    be reached; read the proposal again later"), though asked again it is declined again."""
    from modeler_agents.llm import failure_kind

    refusal = {**_message(), "content": [], "stop_reason": "refusal",
               "stop_details": {"type": "refusal", "category": "cyber", "explanation": "declined"}}
    with pytest.raises(LLMUnavailableError) as raised:
        ClaudeAPIChat(model="claude-opus-5-5", api_key=TEST_CREDENTIAL, client=ClaudeAPI([(200, refusal)]).client()).complete(
            [{"role": "user", "content": "x"}], [])
    assert failure_kind(raised.value) == "refusal" and "declined the request (cyber)" in str(raised.value)
    # an error raised without a kind (a record of before) is read from its words
    assert failure_kind(LLMUnavailableError("Claude declined the request (policy): no explanation given")) == "refusal"
    assert failure_kind(LLMUnavailableError("x refused the request: HTTP 400: Your credit balance is too low")) == "quota"
