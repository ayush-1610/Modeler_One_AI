"""Chat with tool use for the start-up pipeline's agents (plan §14, decision D-16).

The owner's model runs in-house: Ollama serves `qwen3-coder:30b` on the server, and a LiteLLM proxy in front of it
exposes the OpenAI-compatible Chat Completions protocol under one alias, `qwen-coder`. `OpenAICompatChat` posts
messages and tool schemas and returns the model's text and tool calls; `run_tool_loop` runs the agent loop: the model
calls tools, deterministic handlers check and record what it proposes, and the handlers' answers (including
rejections) go back to the model until it stops calling tools or the turn limit is reached.

Configuration comes only from the host environment, never from the repository:

    MODELER_LLM_PROVIDER=litellm      unset or "disabled" = agents off, every step on its manual path
    LITELLM_BASE=http://<host>:4000/v1  the proxy (default http://127.0.0.1:4000/v1, the API on the same server)
    LITELLM_KEY=...                   the proxy's bearer key
    MODELER_LLM_MODEL=qwen-coder      the proxy's model alias (default)
    MODELER_LLM_TIMEOUT_S=600         a local 30B model reading a long document can take minutes per turn

or Claude on Amazon Bedrock (`modeler_agents.claude`; the admin console sets the same names from its store):

    MODELER_LLM_PROVIDER=bedrock
    MODELER_LLM_MODEL=anthropic.claude-opus-5-5
    BEDROCK_REGION=...                the AWS region
    BEDROCK_API_KEY=...               a Bedrock API key, or AWS_ACCESS_KEY_ID with AWS_SECRET_ACCESS_KEY (or neither:
                                      the AWS credentials the server already has)
    MODELER_LLM_EFFORT=medium         low, medium, high, xhigh or max (unset: the model's own default)
    MODELER_LLM_FALLBACK=...          the model asked when the first declines or stays overloaded (optional)

or any other OpenAI-compatible service (Cerebras, NVIDIA's API catalog, OpenRouter …), its address, key and model given:

    MODELER_LLM_PROVIDER=openai_compat
    OPENAI_COMPAT_BASE=https://…/v1
    OPENAI_COMPAT_KEY=...
    MODELER_LLM_MODEL=...

or a model of NVIDIA's API catalog (its address is fixed; Nemotron Ultra by default):

    MODELER_LLM_PROVIDER=nvidia
    NVIDIA_API_KEY=...                the key from build.nvidia.com
    MODELER_LLM_MODEL=nvidia/nemotron-3-ultra-550b-a55b   (default)

or gpt-oss-120b on GroqCloud (plan 2026-11-21 v2 §9: a third model, chosen per agent in the admin console), through
Groq's OpenAI-compatible endpoint `https://api.groq.com/openai/v1` with the same client as the proxy:

    MODELER_LLM_PROVIDER=groq
    GROQ_API_KEY=...                  the GroqCloud API key
    MODELER_LLM_MODEL=openai/gpt-oss-120b   (default)
    MODELER_LLM_EFFORT=medium         low, medium or high, sent as `reasoning_effort` (unset: the model's own default)

`gemini` stays refused: the hosted Gemini provider was removed on 2026-10-06 and has not come back.

Web search (Ollama's cloud API, its own key) is a tool the agents may call: `modeler_agents.web_search`.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from modeler_agents.run import LLMUnavailableError


@dataclass(frozen=True)
class ProviderDefaults:
    base_url: str
    key_env: str
    model: str


# Defaults only: LITELLM_BASE / MODELER_LLM_MODEL override them per deployment. The owner replaced the hosted providers
# (Gemini, Groq) with the in-house model on 2026-10-06, and brought GroqCloud back as a third model, chosen per agent, on
# 2026-11-21 (plan 2026-11-21 v2 §9); Gemini stays out.
PROVIDERS: dict[str, ProviderDefaults] = {
    "litellm": ProviderDefaults("http://127.0.0.1:4000/v1", "LITELLM_KEY", "qwen-coder"),
    "groq": ProviderDefaults("https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b"),
    # any other service with an OpenAI-compatible Chat Completions endpoint (Cerebras, NVIDIA's API catalog,
    # OpenRouter, Together …): its address, key and model are the console's
    "openai_compat": ProviderDefaults("", "OPENAI_COMPAT_KEY", ""),
    # NVIDIA's API catalog (build.nvidia.com): free trial credits, OpenAI-compatible; Nemotron Ultra by default
    "nvidia": ProviderDefaults("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY", "nvidia/nemotron-3-ultra-550b-a55b"),
}
BASE_ENV = {"litellm": "LITELLM_BASE", "openai_compat": "OPENAI_COMPAT_BASE"}       # GroqCloud's address is fixed
GROQ_EFFORTS = ("low", "medium", "high")      # gpt-oss's `reasoning_effort` on GroqCloud
DEFAULT_TIMEOUT_S = 600.0

_RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str = ""
    # The call exactly as the provider sent it. Echoed back unchanged on the next turn: Gemini attaches a thought
    # signature (`extra_content.google.thought_signature`) that must come back with the call or the turn is refused.
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ChatResult:
    content: str
    tool_calls: tuple[ToolCall, ...]
    finish_reason: str
    usage: dict[str, int]
    model: str
    # the assistant turn exactly as the provider returned it (Claude's content blocks, thinking included), sent back
    # unchanged on the next turn; None where the loop's own shape is enough (the Chat Completions proxy)
    native: tuple[Any, ...] | None = None


class ChatModel(Protocol):
    provider: str
    model: str

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult: ...


class ToolCallRejected(RuntimeError):
    """The provider refused the model's own tool call (GroqCloud checks the arguments against the tool's schema and
    answers HTTP 400): the loop tells the model why, and it calls again."""


class ContextExceeded(LLMUnavailableError):
    """The request is longer than the model takes: a provider's 413 or "maximum context length", or the in-house model
    reporting that it read a cut prompt. `window`: the most it took, in tokens, when the answer says. The tool loop
    leaves its oldest turns out and asks again (`run_tool_loop`); a request that cannot be made short enough fails."""

    def __init__(self, message: str, window: int | None = None):
        super().__init__(message)
        self.window = window


class ModelSwitched(LLMUnavailableError):
    """A chain moved to its next model during a conversation: the tool loop starts the conversation again on it, so one
    model answers the whole of it (a file's reading has one author, and the next provider is sent only what a fresh
    start sends; the governance review, 2026-11-22)."""


class LLMConfigError(RuntimeError):
    """A provider is selected but not usable (unknown name or missing key)."""


@dataclass(frozen=True)
class ModelListing:
    """What an OpenAI-compatible endpoint answered to GET /models: its HTTP status (None: no answer), the model ids it
    lists, and its own words when it refused (a 401 is told apart from an empty list; plan 2026-11-28-one-journey P21)."""

    status: int | None
    ids: tuple[str, ...] = ()
    said: str = ""


class OpenAICompatChat:
    """Chat Completions on an OpenAI-compatible endpoint (the LiteLLM proxy in front of Ollama, or GroqCloud).
    `reasoning_effort` is sent only when given (gpt-oss on GroqCloud); without it the request is the proxy's as before."""

    def __init__(self, *, provider: str, base_url: str, api_key: str, model: str, timeout_s: float = DEFAULT_TIMEOUT_S,
                 max_retries: int = 4, transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep, reasoning_effort: str | None = None):
        self.provider = provider
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.base_url = base_url.rstrip("/")
        self._url = self.base_url + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self._timeout = timeout_s
        self._max_retries = max_retries
        self._transport = transport
        self._sleep = sleep
        # the context window asked of the in-house model (Ollama's `num_ctx`, which LiteLLM passes into its options)
        # once it has cut a prompt; -1 once a larger window was refused. Kept for this client's later requests.
        self.num_ctx = 0
        self._cut: ContextExceeded | None = None
        # in a chain of models (`FallbackChat`), a client that cannot answer says so at once instead of retrying for
        # minutes: the next model takes the request (2026-11-22: five 600 s waits on the in-house model lost 50 minutes)
        self.fail_fast = False
        # the in-house model answers word by word (`stream`): a slow CPU model that is still writing is not cut off by
        # the wait, which then counts between words (the incident's 600 s was a wait for the whole answer at once)
        self.stream = False

    def _post_streamed(self, client: httpx.Client, body: dict[str, Any]) -> tuple[httpx.Response, dict[str, Any] | None]:
        """The request answered as a stream, put back together as one answer (None with an error status, whose body is
        read for the refusal). The wait counts between pieces; the whole answer has STREAM_TOTAL_WAITS waits at most."""
        sent = {**body, "stream": True, "stream_options": {"include_usage": True}}
        with client.stream("POST", self._url, headers=self._headers, json=sent) as response:
            if response.status_code != 200:
                response.read()
                return response, None
            deadline = time.monotonic() + STREAM_TOTAL_WAITS * self._timeout
            return response, _assembled(response.iter_lines(), deadline, self._timeout)

    def listing(self) -> ModelListing:
        """GET /models as the endpoint answered it: the status, the ids, and its words on a refusal (never the key)."""
        try:
            with httpx.Client(timeout=30, transport=self._transport) as client:
                response = client.get(self.base_url + "/models", headers=self._headers)
        except httpx.HTTPError as exc:
            return ModelListing(None, (), f"cannot reach {self.base_url} ({type(exc).__name__})")
        if response.status_code != 200:
            return ModelListing(response.status_code, (), _error_message(response))
        try:
            return ModelListing(200, tuple(sorted(str(m.get("id")) for m in response.json().get("data", []))))
        except (ValueError, AttributeError, TypeError):
            return ModelListing(200, (), "its answer holds no list of models")

    def list_models(self) -> list[str]:
        """The model names the endpoint serves (GET /models); [] when it cannot say."""
        return list(self.listing().ids)

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        body: dict[str, Any] = {"model": self.model, "messages": _plain(messages), "temperature": 0, "stream": False}
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        if self.num_ctx > 0:
            body["num_ctx"] = self.num_ctx
        last_error = ""
        with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    if self.stream:
                        response, streamed = self._post_streamed(client, body)
                    else:
                        response, streamed = client.post(self._url, headers=self._headers, json=body), None
                except httpx.TimeoutException:
                    last_error = f"no answer within {self._timeout:g} s (raise MODELER_LLM_TIMEOUT_S for long documents)"
                    if self.fail_fast or attempt >= 1:
                        break      # a model that took the whole wait once will take it again: no five-fold wait
                except httpx.ConnectError as exc:
                    last_error = f"cannot reach {self.base_url} ({exc}); " + (
                        "is the LiteLLM proxy running and LITELLM_BASE right?" if self.provider == "litellm"
                        else "may the server reach it (its network's allowed hosts)?")
                    if self.fail_fast:
                        break
                except httpx.HTTPError as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                else:
                    if response.status_code == 200:
                        try:
                            result = _parse(streamed if streamed is not None else response.json(), self.model,
                                            inline_tools=bool(tools))
                        except ValueError as exc:
                            raise LLMUnavailableError(f"{self.provider} answered with something that is not JSON: {exc}") from exc
                        try:
                            _check_context(self, body, result)
                        except ContextExceeded as cut:
                            if self.provider != "litellm" or self.num_ctx:
                                raise
                            # the in-house model cut the prompt: ask Ollama for a larger window and send it again
                            self.num_ctx, self._cut, body["num_ctx"] = LARGER_CONTEXT, cut, LARGER_CONTEXT
                            continue
                        self._cut = None
                        return result
                    if self._cut is not None and "num_ctx" in body:
                        # the larger window was refused (too little memory for it, say): the server's own window stays,
                        # and the tool loop fits the conversation into it
                        cut, self._cut, self.num_ctx = self._cut, None, -1
                        raise cut
                    if self.stream and response.status_code in (400, 404, 422) and "stream" in _error_message(response).lower():
                        self.stream = False         # a server that does not stream answers whole: asked again so
                        continue
                    raise_refusal(self, response)
                    last_error = f"HTTP {response.status_code}: {_error_message(response)}"
                    wait = _retry_after(response)
                    if wait is not None and attempt < self._max_retries and not (self.fail_fast and wait > FAIL_FAST_WAIT_S):
                        self._sleep(wait)   # a rate limit says when to come back (GroqCloud's per-minute token budget)
                        continue
                    if self.fail_fast and attempt >= 1:
                        break               # in a chain: one more try, then the next model
                if attempt < self._max_retries:
                    self._sleep(min(2.0 ** (attempt + 1), 30.0))
        raise LLMUnavailableError(f"{self.provider} unavailable: {last_error}")


RETRY_AFTER_MAX_S = 90.0
STREAM_TOTAL_WAITS = 3      # a streamed answer may take three times the wait in all, as long as it keeps coming


def _assembled(lines: Any, deadline: float, timeout_s: float) -> dict[str, Any]:
    """A streamed answer (server-sent events of Chat Completions chunks) as the one answer a whole request returns:
    the text joined, each tool call's pieces joined by its index, the last finish reason, the usage chunk. An error
    sent inside the stream is raised; nothing half received is used."""
    text: list[str] = []
    calls: dict[int, dict[str, Any]] = {}
    finish, usage, model = "", {}, ""
    for raw in lines:
        if time.monotonic() > deadline:
            raise LLMUnavailableError(f"no answer within {STREAM_TOTAL_WAITS * timeout_s:g} s, though it was still writing")
        line = raw.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            break
        try:
            chunk = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if chunk.get("error"):
            error = chunk["error"]
            raise LLMUnavailableError(f"the answer broke off: {error.get('message', error) if isinstance(error, dict) else error}")
        model = chunk.get("model") or model
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            if delta.get("content"):
                text.append(str(delta["content"]))
            for piece in delta.get("tool_calls") or []:
                slot = calls.setdefault(int(piece.get("index") or 0),
                                        {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if piece.get("id"):
                    slot["id"] = piece["id"]
                function = piece.get("function") or {}
                if function.get("name"):
                    slot["function"]["name"] = function["name"]
                arguments = function.get("arguments")
                if arguments:
                    slot["function"]["arguments"] += arguments if isinstance(arguments, str) else json.dumps(arguments)
            if choice.get("finish_reason"):
                finish = choice["finish_reason"]
    message: dict[str, Any] = {"role": "assistant", "content": "".join(text)}
    if calls:
        message["tool_calls"] = [calls[i] for i in sorted(calls)]
    return {"model": model, "choices": [{"message": message, "finish_reason": finish}], "usage": usage}
FAIL_FAST_WAIT_S = 20.0     # in a chain, a rate limit asking for a longer wait hands the request to the next model
# what an OpenAI-compatible endpoint is sent of a message: a Claude turn's own blocks (`native`) stay with Claude, so a
# conversation can go on with another provider
_MESSAGE_KEYS = ("role", "content", "tool_calls", "tool_call_id", "name")


def _plain(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in m.items() if k in _MESSAGE_KEYS} for m in messages]
# a request of this many characters or more is at least this many tokens (JSON and English run 3–4.5 characters a
# token); a model that reports reading under half of that saw a cut prompt
CHARS_PER_TOKEN_MAX = 4.5
CUT_PROMPT_SHARE = 0.5


#: the window asked of the in-house model once it cuts a prompt (LiteLLM passes `num_ctx` into Ollama's options; checked
#: 2026-11-22 against LiteLLM's `ollama_chat/` and `ollama/` routes, and an `openai/` route ignores it)
LARGER_CONTEXT = 32768
#: what the in-house model's context window is raised to, and how (said when even a fitted request does not fit)
RAISE_CONTEXT = ("raise it on the server (Ollama: start it with OLLAMA_CONTEXT_LENGTH=32768, or a model with PARAMETER "
                 "num_ctx 32768) and run again")


def _check_context(chat: OpenAICompatChat, body: dict[str, Any], result: ChatResult) -> None:
    """The in-house model (Ollama behind the proxy) cuts a prompt longer than its context window without saying so, and
    answers from what is left. A reported prompt much shorter than the request is refused as too long for the window
    (`ContextExceeded`, the window being what it read): the tool loop then leaves the oldest turns out itself, keeping
    the instructions and the task, and asks again."""
    seen = result.usage.get("input_tokens", 0)
    least = len(json.dumps(body, ensure_ascii=False)) / CHARS_PER_TOKEN_MAX
    if chat.provider == "litellm" and seen and least > 2000 and seen < CUT_PROMPT_SHARE * least:
        raise ContextExceeded(
            f"the model read {seen} tokens of a request of at least {least:.0f}: its context window is too small and "
            f"the prompt was cut; {RAISE_CONTEXT}", window=int(seen))


_CONTEXT_WORDS = ("context length", "context_length", "context window", "maximum context", "too many tokens",
                  "prompt is too long", "request too large", "reduce the length", "reduce your message size")
#: a refusal that says the account may spend no more (a spend limit reached, its credit or quota spent): it waits for an
#: administrator to raise it, and is told apart from a request refused as the model is set up (`kind="quota"`)
QUOTA_WORDS = ("credit balance", "usage limit", "spend limit", "insufficient_quota", "exceeded your current quota")
_WINDOW_NUMBER = re.compile(r"(?:maximum context length is|context length of|context window of|limit)\D{0,12}(\d{3,7})",
                            re.IGNORECASE)


def _context_refusal(status: int, message: str) -> ContextExceeded | None:
    """A provider's "the request is too long" (HTTP 413, or a 400 naming the context length), with the window it names
    (GroqCloud: "Limit 8000, Requested 9512"; vLLM and NIM: "maximum context length is 8192 tokens")."""
    lowered = message.lower()
    if status != 413 and not (status == 400 and any(w in lowered for w in _CONTEXT_WORDS)):
        return None
    number = _WINDOW_NUMBER.search(message)
    return ContextExceeded(f"the request is longer than the model takes (HTTP {status}: {message})",
                           window=int(number.group(1)) if number else None)


def _retry_after(response: httpx.Response) -> float | None:
    """How long a 429 asks the client to wait (the Retry-After header, in seconds), at most RETRY_AFTER_MAX_S."""
    if response.status_code != 429:
        return None
    if "per day" in _error_message(response).lower():
        # a daily budget is spent: waiting minutes does not help; say so at once
        raise LLMUnavailableError(f"the provider's daily limit is reached: {_error_message(response)}")
    try:
        return min(max(float(response.headers.get("retry-after", "")), 0.5), RETRY_AFTER_MAX_S)
    except ValueError:
        return None


def raise_refusal(chat: OpenAICompatChat, response: httpx.Response) -> None:
    """A non-retryable answer becomes an error that says what to fix (the key, the model name); retryable ones return."""
    status, message = response.status_code, _error_message(response)
    if status in _RETRY_STATUS:
        return
    if status == 400 and any(w in message.lower() for w in ("tool call validation failed", "failed to parse tool call",
                                                             "tool_use_failed")):
        raise ToolCallRejected(message)
    if (too_long := _context_refusal(status, message)) is not None:
        raise too_long
    if status in (401, 403):
        key_env = PROVIDERS[chat.provider].key_env if chat.provider in PROVIDERS else "the provider's key"
        raise LLMUnavailableError(f"{chat.provider} rejected the key (HTTP {status}: {message}); check {key_env}", kind="key")
    lowered = message.lower()
    if status in (400, 404) and ("model" in lowered and any(w in lowered for w in ("not found", "invalid", "no such", "does not exist"))):
        served = chat.list_models()
        raise LLMUnavailableError(f"{chat.provider} does not serve the model {chat.model!r} (HTTP {status}: {message}); "
                                  f"it serves: {', '.join(served) or 'unknown'} — set MODELER_LLM_MODEL", kind="model")
    if status in (400, 402) and any(w in lowered for w in QUOTA_WORDS):
        raise LLMUnavailableError(f"{chat.provider} refused the request: HTTP {status}: {message}; its account's limit is "
                                  "reached", kind="quota")
    # any other 400 comes back the same when asked again: how the model is set up, not a passing outage (P21)
    raise LLMUnavailableError(f"{chat.provider} refused the request: HTTP {status}: {message}",
                              kind="request" if status == 400 else "")


def _error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message", ""))[:300]
    return str(data)[:300]


_INLINE_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def _inline_calls(content: str) -> list[dict[str, Any]]:
    """Tool calls a model wrote into its text (`<tool_call>{"name": …, "arguments": …}</tool_call>`, Qwen's own format)
    when the server did not turn them into `tool_calls`."""
    out = []
    for index, block in enumerate(_INLINE_CALL.findall(content or "")):
        try:
            call = json.loads(block)
        except json.JSONDecodeError:
            call = {"name": "", "arguments": block}
        out.append({"id": f"inline_{uuid.uuid4().hex[:8]}", "type": "function",
                    "function": {"name": call.get("name", ""), "arguments": call.get("arguments", {})}})
    return out


def _parse(data: dict[str, Any], model: str, *, inline_tools: bool = False) -> ChatResult:
    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    raw_calls = message.get("tool_calls") or []
    content = _THINK.sub("", str(message.get("content") or "")).strip()   # a model's reasoning, never sent on
    if not raw_calls and inline_tools and "<tool_call>" in content:
        raw_calls = _inline_calls(content)
        content = _INLINE_CALL.sub("", content).strip()
    calls = []
    for index, call in enumerate(raw_calls):
        function = call.get("function") or {}
        raw = function.get("arguments") or "{}"
        try:
            arguments = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except json.JSONDecodeError:
            arguments = {"__unparsed__": raw}
        # an id unique in the conversation (nine letters and digits: what every provider takes) when the provider gave
        # none; such a call is sent back in the standard shape, under that id
        given = str(call.get("id") or "")
        rebuilt = not given or given.startswith("inline_")
        calls.append(ToolCall(id=given or f"c{uuid.uuid4().hex[:8]}", name=str(function.get("name", "")),
                              arguments=arguments if isinstance(arguments, dict) else {"__unparsed__": raw},
                              raw_arguments=raw if isinstance(raw, str) else json.dumps(raw),
                              raw={} if rebuilt else dict(call)))
    usage = data.get("usage") or {}
    return ChatResult(
        content=content, tool_calls=tuple(calls),
        finish_reason=str(choice.get("finish_reason") or ""),
        usage={"input_tokens": int(usage.get("prompt_tokens") or 0), "output_tokens": int(usage.get("completion_tokens") or 0)},
        model=str(data.get("model") or model),
    )


def chat_model_from_env(env: Mapping[str, str] | None = None) -> ChatModel | None:
    """The configured provider, or None when agents are off (`MODELER_LLM_PROVIDER` unset or "disabled")."""
    env = os.environ if env is None else env
    provider = (env.get("MODELER_LLM_PROVIDER") or "").strip().lower()
    if provider in ("", "disabled", "none"):
        return None
    if provider == "gemini":
        raise LLMConfigError("MODELER_LLM_PROVIDER=gemini is no longer supported: since 2026-10-06 the agents use the "
                             "in-house model, Claude on Bedrock or gpt-oss-120b on GroqCloud. Set MODELER_LLM_PROVIDER=litellm "
                             "with LITELLM_BASE and LITELLM_KEY in ~/.modeler-secrets.env (template: "
                             "deploy/server/modeler-secrets.env.example), or choose each agent's model in the admin console")
    if provider == "bedrock":
        return _bedrock(env)
    if provider == "anthropic":
        return _anthropic(env)
    defaults = PROVIDERS.get(provider)
    if defaults is None:
        raise LLMConfigError(f"unknown MODELER_LLM_PROVIDER {provider!r}; use one of: {', '.join(PROVIDERS)}, bedrock, "
                             "anthropic or disabled")
    key = (env.get(defaults.key_env) or "").strip()
    if not key:
        raise LLMConfigError(f"MODELER_LLM_PROVIDER={provider} needs {defaults.key_env} in the environment")
    try:
        timeout = float(env.get("MODELER_LLM_TIMEOUT_S") or DEFAULT_TIMEOUT_S)
    except ValueError as exc:
        raise LLMConfigError(f"MODELER_LLM_TIMEOUT_S must be a number of seconds, not {env.get('MODELER_LLM_TIMEOUT_S')!r}") from exc
    effort = None
    if provider == "groq":           # the proxy's request stays as it was: no effort for it
        effort = (env.get("MODELER_LLM_EFFORT") or "").strip().lower() or None
        if effort and effort not in GROQ_EFFORTS:
            raise LLMConfigError(f"MODELER_LLM_EFFORT for groq must be one of {', '.join(GROQ_EFFORTS)}, not {effort!r}")
    base_env = BASE_ENV.get(provider)
    if provider == "openai_compat" and not ((env.get("OPENAI_COMPAT_BASE") or "").strip() and (env.get("MODELER_LLM_MODEL") or "").strip()):
        raise LLMConfigError("MODELER_LLM_PROVIDER=openai_compat needs OPENAI_COMPAT_BASE (the service's …/v1 address) and "
                             "MODELER_LLM_MODEL")
    chat = OpenAICompatChat(
        provider=provider, base_url=((env.get(base_env) if base_env else None) or defaults.base_url).strip(), api_key=key,
        model=(env.get("MODELER_LLM_MODEL") or defaults.model).strip(), timeout_s=timeout, reasoning_effort=effort,
    )
    # the in-house model streams unless MODELER_LLM_STREAM=0 (a proxy that cannot stream with tools)
    chat.stream = provider == "litellm" and (env.get("MODELER_LLM_STREAM") or "1").strip() != "0"
    return chat


def _claude_options(env: Mapping[str, str], provider: str) -> tuple[str, str | None, float]:
    """The model, effort and timeout every Claude connection takes from its configuration."""
    from modeler_agents.claude import EFFORTS

    model = (env.get("MODELER_LLM_MODEL") or "").strip()
    if not model:
        example = "anthropic.claude-opus-5-5" if provider == "bedrock" else "claude-opus-5-5"
        raise LLMConfigError(f"MODELER_LLM_PROVIDER={provider} needs MODELER_LLM_MODEL (e.g. {example})")
    effort = (env.get("MODELER_LLM_EFFORT") or "").strip() or None
    if effort and effort not in EFFORTS:
        raise LLMConfigError(f"MODELER_LLM_EFFORT must be one of {', '.join(EFFORTS)}, not {effort!r}")
    try:
        timeout = float((env.get("MODELER_LLM_TIMEOUT_S") or "").strip() or DEFAULT_TIMEOUT_S)
    except ValueError as exc:
        raise LLMConfigError("MODELER_LLM_TIMEOUT_S must be a number of seconds") from exc
    return model, effort, timeout


def _anthropic(env: Mapping[str, str]) -> ChatModel:
    """Claude on Anthropic's own API with a Console key (decision D1, 2026-11-24)."""
    from modeler_agents.claude import ClaudeAPIChat, model_for

    key = (env.get("ANTHROPIC_API_KEY") or "").strip()
    if not key:
        raise LLMConfigError("MODELER_LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY: add the Console key in the admin "
                             "console (Keys)")
    model, effort, timeout = _claude_options(env, "anthropic")
    fallback = (env.get("MODELER_LLM_FALLBACK") or "").strip()
    # each id in the Claude API's own form, whatever form the setting holds (a Bedrock id answered 404, 2026-11-28)
    return ClaudeAPIChat(model=model_for("anthropic", model), api_key=key, effort=effort,
                         fallback=model_for("anthropic", fallback) or None, timeout_s=timeout)


def _bedrock(env: Mapping[str, str]) -> ChatModel:
    from modeler_agents.claude import EFFORTS, ClaudeBedrockChat, model_for

    def get(name: str) -> str:
        return (env.get(name) or "").strip()

    model, region = get("MODELER_LLM_MODEL"), get("BEDROCK_REGION") or get("AWS_REGION")
    if not model:
        raise LLMConfigError("MODELER_LLM_PROVIDER=bedrock needs MODELER_LLM_MODEL (e.g. anthropic.claude-opus-5-5)")
    if not region:
        raise LLMConfigError("MODELER_LLM_PROVIDER=bedrock needs BEDROCK_REGION, the AWS region")
    effort = get("MODELER_LLM_EFFORT") or None
    if effort and effort not in EFFORTS:
        raise LLMConfigError(f"MODELER_LLM_EFFORT must be one of {', '.join(EFFORTS)}, not {effort!r}")
    try:
        timeout = float(get("MODELER_LLM_TIMEOUT_S") or DEFAULT_TIMEOUT_S)
    except ValueError as exc:
        raise LLMConfigError("MODELER_LLM_TIMEOUT_S must be a number of seconds") from exc
    return ClaudeBedrockChat(model=model_for("bedrock", model), region=region, api_key=get("BEDROCK_API_KEY") or None,
                             aws_access_key=get("AWS_ACCESS_KEY_ID") or None, aws_secret_key=get("AWS_SECRET_ACCESS_KEY") or None,
                             effort=effort, fallback=model_for("bedrock", get("MODELER_LLM_FALLBACK")) or None,
                             timeout_s=timeout)


#: how long a model rests after it failed in a way that will repeat (seconds): no answer in time or no connection, a
#: daily limit spent, a refused key, a model not served, an account's limit reached. A server error on one request rests
#: nothing unless it repeats across conversations (NVIDIA answered 502 to one document only, 2026-11-22). A request
#: refused as it is set up (`request`, a 400) rests nothing: the rest is kept per model, and the 400 may be one agent's
#: own setting (an effort the model does not take), so it would rest the model for every agent (the review of P21); it
#: answers at once, so asking again costs no wait. The rests are this process's own: an administrator's change of a key
#: or a model ends the rests it can fix (`ModelHealth.forgive`), and no other.
REST_S = {"timeout": 600.0, "connect": 600.0, "daily": 6 * 3600.0, "key": 3600.0, "model": 3600.0, "quota": 3600.0,
          "server": 600.0}
#: the rests an administrator's change of a key or a model can end: a refused key, a model not served, an account's limit
#: (a new key may serve other models, or be of an account with credit). No answer, no connection and a daily limit are the
#: provider's own, and stay (the incident of 2026-11-22 cost 600 s a stage on a model that did not answer)
SETUP_RESTS = ("key", "model", "quota")
SERVER_ERRORS_TO_REST = 3            # server errors in different conversations within REST_S["server"] rest a model
#: the largest request a provider takes (tokens) when it is fixed and small: GroqCloud's free tier
REQUEST_CAP = {"groq": 8000}


def failure_kind(exc: BaseException) -> str:
    """What kind of failure an unavailable model's error is: timeout, connect, daily, key (a refused key or credentials),
    model (a model the provider does not serve), quota (the account's spend limit or credit reached), request (a 400 the
    provider gives for how the model is set up), refusal (the model declined the request), context (a request too long,
    the caller's to shorten) or server. The client's own `kind` first; the wording only for an error raised without one.
    Key, model, quota and request wait for an administrator (Admin → Keys or Models), never for the clock."""
    if isinstance(exc, ContextExceeded):
        return "context"
    if getattr(exc, "kind", ""):
        return exc.kind
    e = str(exc).lower()
    for kind, words in (("timeout", ("no answer within", "timed out")), ("connect", ("cannot reach",)),
                        ("daily", ("daily limit", "per day")),
                        ("key", ("rejected the key", "refused the key", "refused the credentials")),
                        ("model", ("does not serve the model",)), ("quota", QUOTA_WORDS),
                        ("request", ("refused the request (400)", "refused the request: http 400")),
                        ("refusal", ("declined the request",))):
        if any(w in e for w in words):
            return kind
    return "server"


class ModelHealth:
    """Which models are resting after a failure that will repeat, shared by every conversation of the process: a model
    that did not answer in time is not waited on again by the next stage or file (the incident cost 600 s a stage).
    Each rest is kept with its kind, so an administrator's change ends only the rests it can fix (`forgive`)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._until: dict[str, dict[str, float]] = {}       # a model's key -> each kind of rest -> until when
        self._server: dict[str, list[float]] = {}

    def usable(self, key: str) -> bool:
        with self._lock:
            return max(self._until.get(key, {}).values(), default=0.0) <= self._clock()

    def failed(self, key: str, kind: str) -> None:
        now = self._clock()
        with self._lock:
            if kind == "server":
                recent = [t for t in self._server.get(key, []) if now - t < REST_S["server"]] + [now]
                self._server[key] = recent
                if len(recent) < SERVER_ERRORS_TO_REST:
                    return
            if kind in REST_S:
                rests = self._until.setdefault(key, {})
                rests[kind] = max(rests.get(kind, 0.0), now + REST_S[kind])

    def forgive(self, *, providers: Collection[str] = (), models: Collection[tuple[str, str]] = (),
                kinds: Collection[str] = SETUP_RESTS) -> list[str]:
        """End the rests of `kinds` (a refused key, a model not served, an account's limit) of the models an
        administrator's change can fix: every model of `providers` (a key made active for it), and each (provider,
        model id) of `models` (an agent's model changed). Every other rest stays: a model that did not answer, or whose
        daily limit is spent, is not waited on again because an unrelated setting changed (the review of P21). The keys
        whose rests ended."""
        ended = []
        with self._lock:
            for key, rests in self._until.items():
                provider, _base, model = key.split("|", 2)
                if provider not in providers and (provider, model) not in models:
                    continue
                if [kind for kind in kinds if rests.pop(kind, None) is not None]:
                    ended.append(key)
        return ended

    def reset(self) -> None:
        """End every rest (a test's clean start)."""
        with self._lock:
            self._until.clear()
            self._server.clear()


HEALTH = ModelHealth()


class FallbackChat:
    """Several chat models in order, the agent's own first (the owner, 2026-11-22: "if any model is unavailable, switch
    at that moment to another, so the task continues"). Each conversation (`conversation()`, which the tool loop takes
    once) starts on the first model that is not resting and keeps its own place in the chain, so parallel files never
    move each other. When its model cannot answer (no answer in time, a daily limit spent, the provider down or refusing
    the key, the model not served, a request longer than its window) the request goes to the next model that can take
    it, and a conversation under way starts again there (`ModelSwitched`). A model's own malformed tool call stays with
    it. A failure that will repeat rests the model for the next conversations too (`ModelHealth`)."""

    def __init__(self, models: Sequence[ChatModel], labels: Sequence[str] | None = None,
                 health: ModelHealth | None = None):
        if not models:
            raise ValueError("a chain needs at least one model")
        self.models = list(models)
        self.labels = list(labels) if labels else [f"{m.provider}/{m.model}" for m in self.models]
        self.health = health or HEALTH
        self.switches: list[dict[str, str]] = []     # every conversation's, for the stage that used the chain
        self._lock = threading.Lock()
        for m in self.models[:-1]:          # every model but the last hands over at once
            if hasattr(m, "fail_fast"):
                m.fail_fast = True

    def key(self, i: int) -> str:
        m = self.models[i]
        return f"{m.provider}|{getattr(m, 'base_url', '')}|{m.model}"

    @property
    def provider(self) -> str:
        return self.models[0].provider

    @property
    def model(self) -> str:
        return self.models[0].model

    @property
    def label(self) -> str:
        return self.labels[0]

    def conversation(self, avoid: str = "") -> ChainConversation:
        """This conversation's place in the chain; `avoid` (provider/model): a model it should not start on (the
        checker is not the model that wrote what it checks), unless no other can answer."""
        return ChainConversation(self, avoid=avoid)

    def start(self, avoid: str = "") -> int:
        """The model a new conversation starts on, without starting one: the first that is not resting and is not
        `avoid`, else the first not resting, else the first."""
        usable = [i for i in range(len(self.models)) if self.health.usable(self.key(i))]
        other = [i for i in usable if f"{self.models[i].provider}/{self.models[i].model}" != avoid]
        return (other or usable or [0])[0]

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        return self.conversation().complete(messages, tools)      # one request on its own: a conversation of one


class ChainConversation:
    """One conversation's place in a chain: its model, the switches it made, and what each model answered."""

    def __init__(self, chain: FallbackChat, avoid: str = ""):
        self.chain = chain
        self.index = chain.start(avoid)
        self.switches: list[dict[str, str]] = []
        # the models this conversation could not use: each one that failed in it, and each it passed over as resting
        # after a failure (`tried_on`)
        self._passed: list[int] = [i for i in range(self.index) if not chain.health.usable(chain.key(i))]
        if self.index:
            why = ("it is resting after a recent failure" if not chain.health.usable(chain.key(0))
                   else "a second opinion: not the model that wrote what it checks")
            self._switched({"from": chain.labels[0], "to": chain.labels[self.index], "why": why})

    def _switched(self, change: dict[str, str]) -> None:
        self.switches.append(change)
        with self.chain._lock:
            self.chain.switches.append(change)

    @property
    def provider(self) -> str:
        return self.chain.models[self.index].provider

    @property
    def model(self) -> str:
        return self.chain.models[self.index].model

    @property
    def label(self) -> str:
        return self.chain.labels[self.index]

    @property
    def tried_on(self) -> tuple[str, ...]:
        """Every model (provider/model id) this conversation could not use, the one it is on last: each failed here, or
        rested after a failure. A step no model of the chain could answer names them all as its
        blocker, so a key made active for any of them resumes it (the review of P21)."""
        on = [*(i for i in self._passed if i != self.index), self.index]
        return tuple(dict.fromkeys(f"{self.chain.models[i].provider}/{self.chain.models[i].model}" for i in on))

    def _next(self, after: int, too_long: ContextExceeded | None) -> int | None:
        for i in range(after + 1, len(self.chain.models)):
            if not self.chain.health.usable(self.chain.key(i)):
                self._passed.append(i)
                continue
            cap = REQUEST_CAP.get(self.chain.models[i].provider)
            if too_long is not None and cap is not None and too_long.window is not None and cap <= too_long.window:
                continue                    # a request too long for one window goes only to a larger one
            return i
        return None

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        while True:
            try:
                return self.chain.models[self.index].complete(messages, tools)
            except ToolCallRejected:
                raise
            except LLMUnavailableError as exc:
                kind = failure_kind(exc)
                if kind != "context":
                    self.chain.health.failed(self.chain.key(self.index), kind)
                    self._passed.append(self.index)
                nxt = self._next(self.index, exc if isinstance(exc, ContextExceeded) else None)
                if nxt is None:
                    raise
                self._switched({"from": self.chain.labels[self.index], "to": self.chain.labels[nxt], "why": str(exc)[:300],
                                "kind": kind})
                self.index = nxt
                if len(messages) > 2:
                    # a conversation under way starts again on the next model (`run_tool_loop`), never goes on there
                    raise ModelSwitched(f"{self.switches[-1]['from']} could not answer; starting again on "
                                        f"{self.switches[-1]['to']}") from exc


def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None, *,
         model: ChatModel | None = None) -> ChatResult:
    """One chat completion on the configured model (raises LLMConfigError when agents are off)."""
    model = model or chat_model_from_env()
    if model is None:
        raise LLMConfigError("agents are off: set MODELER_LLM_PROVIDER=litellm (with LITELLM_BASE and LITELLM_KEY), bedrock "
                             "or groq (with GROQ_API_KEY)")
    return model.complete(messages, tools or [])


# --- the agent loop -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Tool:
    """A tool the model may call. `handler` receives the parsed arguments and returns the text the model sees."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., str]

    def schema(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                 "parameters": self.parameters}}


#: the task message's key for the length of its shared start (`run_tool_loop(shared=…)`); only Claude's client reads it,
#: the Chat Completions clients send the message's standard keys only (`_plain`)
CACHE_PREFIX = "cache_prefix_chars"


@dataclass
class LoopOutcome:
    status: Literal["COMPLETED", "INCOMPLETE", "LLM_UNAVAILABLE"]
    final_text: str
    turns: int
    usage: dict[str, int] = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    error: str = ""
    answered_by: str = ""          # the model that answered last (a chain's: the one the conversation ended on)
    answered_on: str = ""          # that model as provider/model id (who wrote it, whatever its label)
    # LLM_UNAVAILABLE's kind (`failure_kind`: timeout, connect, daily, key, model, quota, request, refusal, server;
    # "context" for a request too long for the model even shortened): a caller pauses on a failure that passes, and
    # shortens a request that is too long
    failure: str = ""
    # LLM_UNAVAILABLE's models (provider/model id): every one the conversation could not use, `answered_on` last (a
    # chain's; a single model's is that model)
    tried_on: tuple[str, ...] = ()


def run_tool_loop(model: ChatModel, *, system: str, user: str, tools: list[Tool], max_turns: int = 30,
                  log_step: Callable[[dict[str, Any]], None] = lambda step: None, shared: str = "",
                  on_restart: Callable[[], None] = lambda: None) -> LoopOutcome:
    """Let the model work through `tools` until it answers without calling one, or `max_turns` is reached.

    `shared`: the start of the task that many conversations share word for word (the Data room's delivery block, the
    same for every file of a delivery); the task is `shared` then `user`. The task message carries the shared part's
    length (`CACHE_PREFIX`), so a client that caches a prefix (Claude) can mark the end of that part, and the next file's
    request reads it from the cache; the other clients send the task as one text.

    Every model turn and every tool call (arguments and the handler's answer) is passed to `log_step`, the agent run's
    append-only step log. A handler that raises answers the model with the error instead of ending the run.

    When a chain moves to its next model during the conversation (`ModelSwitched`), the conversation starts again from
    its beginning on that model and never goes on with the other model's turns. `on_restart` is called first, so the
    caller drops what the step kept from the earlier model (its submitted answer): what is saved after is the next
    model's alone, and the model the outcome names is the one that wrote it (plan 2026-11-24 §4)."""
    by_name = {t.name: t for t in tools}
    schemas = [t.schema() for t in tools]
    model = model.conversation() if hasattr(model, "conversation") else model     # a chain: this loop's own place in it

    def who() -> str:
        return getattr(model, "label", "") or f"{model.provider}/{model.model}"

    def ident() -> str:
        return f"{model.provider}/{model.model}"

    def tried() -> tuple[str, ...]:
        return tuple(getattr(model, "tried_on", ()) or (ident(),))
    task: dict[str, Any] = {"role": "user", "content": shared + user}
    if shared and user:
        task[CACHE_PREFIX] = len(shared)
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}, task]
    usage: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}
    window: int | None = None          # the model's context window, in tokens, once a refusal has said it
    share = FIT_SHARE
    made: dict[str, tuple[list[int], str]] = {}   # each call (name and arguments) -> its turns and its last answer
    repeating = 0                      # turns in a row whose every call was made before with the same answer
    # an agent that answers through one submit tool (`submit_…`) is told, two turns before its last, to submit what it
    # has: one that kept reading lost everything it found (A6 on Nemotron read files for all ten turns, 2026-11-22)
    submits = [t.name for t in tools if t.name.startswith("submit_")]
    finish = submits[0] if len(submits) == 1 else None
    submitted = False
    for turn in range(1, max_turns + 1):
        if finish and not submitted and max_turns >= 4 and turn == max_turns - 1:
            messages.append({"role": "user", "content": (
                f"Two turns are left. Call {finish} now with what you have found; leave out what you have not found.")})
            log_step({"type": "finish_reminder", "turn": turn, "tool": finish})
        if window is not None:
            messages = _fitted(messages, schemas, window, share)
        switched = len(getattr(model, "switches", ()))

        def log_switches(turn: int = turn, switched: int = switched) -> None:
            for change in getattr(model, "switches", [])[switched:]:
                log_step({"type": "model_switch", "turn": turn, **change})

        asked = time.monotonic()
        try:
            result = model.complete(messages, schemas)
        except ContextExceeded as exc:
            log_switches()
            # too long for the model: the oldest turns are left out (what their tool calls recorded is kept) and the
            # model is asked again; each further refusal fits tighter, and a request that cannot shrink fails
            sent = _size(messages, schemas) / CHARS_PER_TOKEN_FIT
            if window is not None:
                share *= 0.75
            window = min(window or exc.window or int(sent * 0.6), exc.window or int(sent * 0.6))
            fitted = _fitted(messages, schemas, window, share)
            log_step({"type": "context_fitted", "turn": turn, "window": window, "error": str(exc),
                      "messages": [len(messages), len(fitted)]})
            if (_size(fitted, schemas) >= _size(messages, schemas)
                    or _size(fitted, schemas) > window * share * CHARS_PER_TOKEN_FIT):
                tail = RAISE_CONTEXT if model.provider == "litellm" else "choose a model with a longer context for this agent"
                return LoopOutcome("LLM_UNAVAILABLE", "", turn - 1, usage, error=(
                    f"the agent's instructions and material do not fit the model's context window ({window} tokens) "
                    f"even with its earlier turns left out; {tail} ({exc})"), answered_by=who(), answered_on=ident(),
                    failure="context")
            messages = fitted
            continue
        except ModelSwitched as exc:
            # the chain's next model starts the conversation again, with a whole turn budget of its own; a caller that
            # keeps the step's answer drops what the earlier model gave (`on_restart`: the Data room), so the answer kept is
            # the next model's; what other agents' tool calls recorded stays, as before
            log_switches()
            log_step({"type": "conversation_restarted", "turn": turn, "on": getattr(model, "label", ""), "why": str(exc)})
            on_restart()
            again = run_tool_loop(model, system=system, user=user, tools=tools, max_turns=max_turns, log_step=log_step,
                                  shared=shared, on_restart=on_restart)
            merged = {k: usage.get(k, 0) + again.usage.get(k, 0) for k in {*usage, *again.usage}}
            return LoopOutcome(again.status, again.final_text, turn - 1 + again.turns, merged, error=again.error,
                               answered_by=again.answered_by, answered_on=again.answered_on, failure=again.failure,
                               tried_on=again.tried_on)
        except ToolCallRejected as exc:
            log_step({"type": "tool_call_rejected", "turn": turn, "error": str(exc)})
            messages.append({"role": "user", "content": f"Your last tool call was refused: {exc}. Call the tool again with "
                                                        "arguments that match its schema exactly."})
            continue
        except LLMUnavailableError as exc:
            log_switches()
            log_step({"type": "llm_unavailable", "turn": turn, "error": str(exc)})
            return LoopOutcome("LLM_UNAVAILABLE", "", turn - 1, usage, error=str(exc), answered_by=who(), answered_on=ident(),
                               failure=failure_kind(exc), tried_on=tried())
        log_switches()
        for name, tokens in result.usage.items():     # the cache's reads and writes too, where the provider reports them
            usage[name] = usage.get(name, 0) + int(tokens or 0)
        log_step({"type": "model_turn", "turn": turn, "model": result.model, "content": result.content,
                  "tool_calls": [{"id": c.id, "name": c.name, "arguments": c.arguments} for c in result.tool_calls],
                  "usage": result.usage, "ms": int((time.monotonic() - asked) * 1000)})   # the call, retries included
        if not result.tool_calls:
            return LoopOutcome("COMPLETED", result.content, turn, usage, answered_by=who(), answered_on=ident())
        turn_message: dict[str, Any] = {"role": "assistant", "content": result.content or None,
                                        "tool_calls": [_sent_back(c) for c in result.tool_calls]}
        if result.native is not None:     # the provider's own turn, sent back unchanged (Claude's thinking blocks)
            turn_message["native"] = result.native
        messages.append(turn_message)
        repeated = 0
        for call in result.tool_calls:
            submitted = submitted or call.name == finish
            tool = by_name.get(call.name)
            if tool is None:
                answer = f"ERROR: unknown tool {call.name!r}; available: {', '.join(by_name)}"
            elif "__unparsed__" in call.arguments:
                answer = ("ERROR: the arguments were not valid JSON; call the tool again with one JSON object. You wrote: "
                          + str(call.arguments["__unparsed__"])[:UNPARSED_SHOWN])
            else:
                try:
                    answer = tool.handler(**call.arguments)
                except TypeError as exc:
                    answer = f"ERROR: wrong arguments for {call.name}: {exc}"
                except Exception as exc:  # noqa: BLE001 - the model must hear what went wrong, the run must go on
                    answer = f"ERROR: {type(exc).__name__}: {exc}"
            # the same call with the same answer again (a model that has lost its earlier turns searches the same words
            # over and over): the answer comes back, and says so; a call whose answer changed is a call that moved on
            signature = call.name + json.dumps(call.arguments, sort_keys=True, default=str)
            turns_before, last = made.get(signature, ([], None))
            made[signature] = ([*turns_before, turn], str(answer))
            if turns_before and str(answer) == last:
                repeated += 1
                answer = (f"NOTE: you made this same call before (turn {', '.join(map(str, turns_before[-3:]))}) and its "
                          "answer is unchanged. Do not repeat it: use what it says, mark the field missing, or finish.\n"
                          + str(answer))
            log_step({"type": "tool_result", "turn": turn, "tool": call.name, "id": call.id, "result": answer})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": answer})
        repeating = repeating + 1 if repeated == len(result.tool_calls) else 0
        if repeating >= REPEAT_LIMIT:
            # going round in circles (on a small context window, it forgets what it found): stopped, so the caller's
            # shorter steps can run instead of spending the remaining turns
            return LoopOutcome("INCOMPLETE", "", turn, usage, error=(
                f"stopped: it repeated the same calls with the same answers {REPEAT_LIMIT} turns in a row"), answered_by=who(), answered_on=ident())
    return LoopOutcome("INCOMPLETE", "", max_turns, usage, error=f"stopped after {max_turns} turns", answered_by=who(), answered_on=ident())


def _sent_back(call: ToolCall) -> dict[str, Any]:
    """A call as the conversation's next request carries it: as the provider gave it, but never with arguments that are
    not JSON. A proxy that parses them fails on that request however often it is sent (T95), so the call goes back with
    none, and what the model wrote is in the answer to it."""
    if "__unparsed__" in call.arguments:
        return {"id": call.id, "type": "function", "function": {"name": call.name, "arguments": "{}"}}
    return call.raw or {"id": call.id, "type": "function",
                        "function": {"name": call.name, "arguments": call.raw_arguments or json.dumps(call.arguments)}}


UNPARSED_SHOWN = 400  # characters of a call that was not JSON shown back to the model that wrote it
REPEAT_LIMIT = 5      # turns in a row of nothing but calls already made, with the same answers, before the loop stops


# fitting a conversation into a known context window: characters a token is taken to be (JSON, hashes and English run
# 2.5–4.5; the low end, so a fitted request is not refused again) and the window's share the request may fill (the rest
# is the answer's and the chat template's)
CHARS_PER_TOKEN_FIT = 3.0
FIT_SHARE = 0.8
LEFT_OUT = ("(Earlier turns of this conversation were shortened or left out to fit the model's context window. Everything "
            "your tool calls recorded is kept; call a tool again for anything you need from them.)")
STUB_CHARS = 240      # an earlier tool answer, shortened to fit: its first characters stay, so the model sees what it did
STUB_TAIL = " … (shortened to fit the model's context window)"


def _size(messages: list[dict[str, Any]], schemas: list[dict[str, Any]]) -> int:
    return len(json.dumps([{k: v for k, v in m.items() if k != "native"} for m in messages], ensure_ascii=False,
                          default=str)) + len(json.dumps(schemas, ensure_ascii=False))


def _fitted(messages: list[dict[str, Any]], schemas: list[dict[str, Any]], window: int, share: float) -> list[dict[str, Any]]:
    """The conversation within `share` of the `window`: the instructions and the task kept, the earlier turns' tool
    answers shortened to their first lines (so the model still sees what it did and does not do it again), then the
    oldest turns (each model turn with its tool answers, never split) left out until it fits, the latest turn always
    kept. Unchanged when it fits; as short as it can be made when it does not."""
    budget = window * share * CHARS_PER_TOKEN_FIT
    if _size(messages, schemas) <= budget:
        return messages
    head, rest = messages[:2], messages[2:]
    turns: list[list[dict[str, Any]]] = []
    for message in rest:
        if message["role"] == "tool" and turns:
            turns[-1].append(message)
        else:
            turns.append([message])
    task = head[1]
    if LEFT_OUT not in str(task.get("content", "")):
        head = [head[0], {**task, "content": f"{task.get('content', '')}\n\n{LEFT_OUT}"}]
    for turn in turns[:-1]:
        for i, m in enumerate(turn):
            text = m.get("content")
            if m["role"] == "tool" and isinstance(text, str) and len(text) > STUB_CHARS + len(STUB_TAIL):
                turn[i] = {**m, "content": text[:STUB_CHARS] + STUB_TAIL}
    while len(turns) > 1 and _size(head + [m for t in turns for m in t], schemas) > budget:
        turns.pop(0)
    return head + [m for t in turns for m in t]
