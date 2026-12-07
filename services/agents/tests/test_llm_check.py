"""T24: `llm_check` works for the Claude providers, whose clients have no base_url and no model list."""

from __future__ import annotations

import pytest

from modeler_agents import llm_check
from modeler_agents.llm import ChatResult, ToolCall

pytestmark = pytest.mark.req("T-41")


class _FakeClaude:
    def __init__(self, provider: str, **extra):
        self.provider, self.model = provider, "claude-test"
        self.__dict__.update(extra)

    def complete(self, messages, tools):
        if tools:
            return ChatResult(content="", tool_calls=(ToolCall(id="1", name="record_dose", arguments={"value": 10, "unit": "mg"}),),
                              finish_reason="tool_calls", usage={}, model=self.model)
        return ChatResult(content="ready", tool_calls=(), finish_reason="stop", usage={"output_tokens": 2}, model=self.model)


@pytest.mark.parametrize("provider,extra,expect", [("anthropic", {}, "model    anthropic claude-test"),
                                                   ("bedrock", {"region": "us-east-1"}, "bedrock claude-test in us-east-1")])
def test_llm_check_ok_for_claude_providers(monkeypatch, capsys, provider, extra, expect):
    monkeypatch.setattr(llm_check, "chat_model_from_env", lambda: _FakeClaude(provider, **extra))
    assert llm_check.main([]) == 0
    out = capsys.readouterr().out
    assert expect in out and "served" not in out and out.rstrip().endswith("OK")
