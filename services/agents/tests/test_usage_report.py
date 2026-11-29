"""The agents' token use read from their run records, and priced per Claude model (the owner, 2026-11-10). Synthetic
runs written through the run store itself."""

from __future__ import annotations

import pytest

from modeler_agents.run_store import FileRunStore
from modeler_agents.usage_report import cost, main, read_runs, report

pytestmark = pytest.mark.req("T-20")


def _run(root, agent: str, turns: list[tuple[int, int, int]]) -> str:
    store = FileRunStore(root, project_id="p1")
    run_id = store.start_run(tenant_id="t1", agent=agent, provider="litellm", model="qwen-coder", campaign_id=None,
                             budget={"max_turns": 10})
    for seq, (turn, tokens_in, tokens_out) in enumerate(turns, start=1):
        usage = {"input_tokens": tokens_in, "output_tokens": tokens_out}
        store.record_step(run_id=run_id, seq=seq, kind="model_turn", content={"type": "model_turn", "turn": turn,
                                                                               "usage": usage}, usage=usage)
        store.record_step(run_id=run_id, seq=seq, kind="tool_result", content={"type": "tool_result"}, usage={})
    store.finish_run(run_id=run_id, status="COMPLETED", input_tokens=sum(t[1] for t in turns),
                     output_tokens=sum(t[2] for t in turns), cost_usd=0.0, summary={})
    return run_id


def test_one_conversation_is_priced_without_and_with_its_history_cached(tmp_path):
    _run(tmp_path, "A1-proposal-intake", [(1, 1000, 100), (2, 1500, 100), (3, 2200, 100)])
    (run,) = read_runs(tmp_path)
    assert (run.input_tokens, run.output_tokens, len(run.turns)) == (4700, 300, 3)
    # uncached: 4,700 input at $4 and 300 output at $20 per million
    assert cost(run, "claude-opus-5-5", cached=False) == pytest.approx((4700 * 4 + 300 * 20) / 1e6)
    # cached: each turn writes only what is new (1,000, 500, 700 at $5) and reads what it sent before (1,000, 1,500 at $0.20)
    assert cost(run, "claude-opus-5-5", cached=True) == pytest.approx((2200 * 5 + 2500 * 0.2 + 300 * 20) / 1e6)


def test_interleaved_conversations_each_read_their_own_history_and_the_shared_prefix(tmp_path):
    # two searches side by side (A2's workers): turn numbers restart, inputs interleave
    _run(tmp_path, "A2-literature", [(1, 800, 50), (1, 900, 50), (2, 1200, 50), (2, 1300, 50)])
    (run,) = read_runs(tmp_path)
    # first conversation writes 800; the second reads the 800 both share and writes 100; each second turn reads its own
    expected = (800 * 5 + (800 * 0.2 + 100 * 5) + (900 * 0.2 + 300 * 5) + (800 * 0.2 + 500 * 5) + 200 * 20) / 1e6
    assert cost(run, "claude-opus-5-5", cached=True) == pytest.approx(expected)


def test_the_report_gives_each_agent_its_runs_tokens_largest_turn_and_costs(tmp_path, capsys):
    _run(tmp_path, "A1-proposal-intake", [(1, 1000, 100), (2, 1500, 100)])
    _run(tmp_path, "A1-proposal-intake", [(1, 3000, 200)])
    _run(tmp_path, "A4-sheet-reading", [(1, 150_000, 10)])
    data = report(read_runs(tmp_path))
    a1 = data["agents"]["A1-proposal-intake"]
    assert (a1["runs"], a1["largest_turn_input"], a1["total_input_tokens"]) == (2, 3000, 5500)
    two_turns, one_turn = sorted(read_runs(tmp_path), key=lambda r: -len(r.turns))[:2]
    assert cost(two_turns, "claude-opus-5-5", cached=True) < cost(two_turns, "claude-opus-5-5", cached=False)
    # a single turn only writes the cache (1.25x) and never reads it back: caching it costs more
    assert cost(one_turn, "claude-opus-5-5", cached=True) > cost(one_turn, "claude-opus-5-5", cached=False)
    # over 100,000 tokens Claude Haiku 5.5 is priced higher ($0.50 / $2.50)
    a4 = data["agents"]["A4-sheet-reading"]
    assert a4["usd_total"]["claude-haiku-5-5"]["uncached"] == pytest.approx((150_000 * 0.5 + 10 * 2.5) / 1e6, abs=0.01)
    assert data["busiest_minute"]["input_tokens"] == 155_500
    assert main(["--root", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "A1-proposal-intake  (2 runs" in printed and "largest turn        150,000 input tokens" in printed


def test_an_empty_or_wrong_root_is_refused_rather_than_reported_as_no_runs(tmp_path, capsys):
    # the owner's first run, 2026-11-10: "$MODELER_READ_ROOT" was unset in the shell and the report said "0 runs"
    assert main(["--root", ""]) == 2
    assert main(["--root", str(tmp_path / "missing")]) == 2
    assert main(["--root", str(tmp_path)]) == 2
    assert "holds no agent runs" in capsys.readouterr().err


def test_a_run_on_claude_is_priced_from_the_cache_it_reported_not_estimated(tmp_path):
    store = FileRunStore(tmp_path, project_id="p1")
    run_id = store.start_run(tenant_id="t1", agent="A1-proposal-intake", provider="bedrock", model="anthropic.claude-opus-5-5",
                             campaign_id=None, budget={})
    for seq, usage in enumerate(({"input_tokens": 40, "output_tokens": 20, "cache_creation_input_tokens": 900,
                                  "cache_read_input_tokens": 0},
                                 {"input_tokens": 30, "output_tokens": 8, "cache_creation_input_tokens": 60,
                                  "cache_read_input_tokens": 900}), start=1):
        store.record_step(run_id=run_id, seq=seq, kind="model_turn", content={"type": "model_turn", "turn": seq,
                                                                               "usage": usage}, usage=usage)
    (run,) = read_runs(tmp_path)
    assert [t.input_tokens for t in run.turns] == [940, 990]          # everything each turn sent
    # $4 uncached, $5 written, $0.20 read, $20 output per million tokens
    assert cost(run, "claude-opus-5-5", cached=True) == pytest.approx(((40 + 30) * 4 + 960 * 5 + 900 * 0.2 + 28 * 20) / 1e6)
    assert cost(run, "claude-opus-5-5", cached=False) == pytest.approx(((940 + 990) * 4 + 28 * 20) / 1e6)


# --- phase 0 (plan 2026-11-28): one log for every agent, with time, cache and what was spent -------------------------


def _room(root, *, runs: list[dict], turns: list[dict]) -> None:
    """A Data room's records as `DataRoomStore` writes them: `runs.jsonl`, `run.json` and `agent_steps.jsonl`."""
    import json

    room = root / "t1" / "projects" / "p9" / "dataroom"
    room.mkdir(parents=True)
    (room / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs[:-1]), encoding="utf-8")
    (room / "run.json").write_text(json.dumps(runs[-1]), encoding="utf-8")
    (room / "agent_steps.jsonl").write_text("".join(json.dumps(t) + "\n" for t in turns), encoding="utf-8")


def _turn(at: str, stage: str, model: str, usage: dict, ms: int) -> dict:
    return {"at": at, "stage": stage, "file": "a.pdf", "model": model, "type": "model_turn", "turn": 1,
            "content": "", "tool_calls": [], "usage": usage, "ms": ms}


def test_the_data_rooms_turns_are_in_the_one_log_with_time_cache_and_what_was_spent(tmp_path):
    claude = {"input_tokens": 1000, "cache_creation_input_tokens": 2000, "cache_read_input_tokens": 7000,
              "output_tokens": 500}
    free = {"input_tokens": 4000, "output_tokens": 300}
    _room(tmp_path, runs=[
        {"run_id": "dr_1", "started_at": "2026-11-27T10:00:00+00:00", "finished_at": "2026-11-27T10:20:00+00:00",
         "state": "done", "actor": "ana"},
        {"run_id": "dr_2", "started_at": "2026-11-28T09:00:00+00:00", "finished_at": None, "state": "running",
         "actor": "ben"}],
        turns=[_turn("2026-11-27T10:02:00+00:00", "question", "claude-opus-5-5", claude, 40_000),
               _turn("2026-11-27T10:05:00+00:00", "extract", "nvidia/nemotron-ultra", free, 25_000),
               _turn("2026-11-27T10:06:00+00:00", "extract", "nvidia/nemotron-ultra", free, 35_000),
               {"at": "2026-11-27T10:06:01+00:00", "stage": "extract", "type": "tool_result", "result": "x"},
               _turn("2026-11-28T09:01:00+00:00", "triage", "claude-opus-5-5", claude, 9_000)])
    runs = {r.run_id: r for r in read_runs(tmp_path)}
    assert set(runs) == {"dr_1/question", "dr_1/extract", "dr_2/triage"}
    a6, a8, a7 = runs["dr_1/question"], runs["dr_1/extract"], runs["dr_2/triage"]
    assert (a6.agent, a8.agent, a7.agent) == ("A6", "A8", "A7")
    assert (a6.tenant, a6.project, a6.started_by, a6.status, a7.status) == ("t1", "p9", "ana", "COMPLETED", "RUNNING")
    # Opus 5.5: $4 input, $5 cache write, $0.20 cache read, $20 output per million; the free model costs nothing
    assert a6.spent_usd == pytest.approx((1000 * 4 + 2000 * 5 + 7000 * 0.2 + 500 * 20) / 1e6)
    assert (a8.spent_usd, a8.model_seconds, len(a8.turns)) == (0.0, 60.0, 2)
    assert (a6.input_tokens, a6.cache_read) == (10_000, 7000)


def test_the_baseline_gives_each_delivery_its_wall_clock_and_each_stage_its_calls_time_cache_and_cost(tmp_path, capsys):
    from modeler_agents.usage_report import deliveries

    claude = {"input_tokens": 1000, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 9000, "output_tokens": 100}
    _room(tmp_path, runs=[{"run_id": "dr_1", "started_at": "2026-11-27T10:00:00+00:00",
                           "finished_at": "2026-11-27T10:12:30+00:00", "state": "done", "actor": "ana"}],
          turns=[_turn("2026-11-27T10:01:00+00:00", "extract", "claude-opus-5-5", claude, 30_000),
                 _turn("2026-11-27T10:02:00+00:00", "question", "claude-opus-5-5", claude, 90_000)])
    (row,) = deliveries(tmp_path)
    assert (row["run_id"], row["state"], row["wall_seconds"]) == ("dr_1", "done", 750)
    assert [s["stage"] for s in row["stages"]] == ["question", "extract"]          # in the run's own order
    total = row["total"]
    assert (total["calls"], total["model_seconds"], total["input_tokens"], total["cache_read_share"]) == (2, 120.0, 20_000, 0.9)
    assert total["spent_usd"] == pytest.approx(2 * (1000 * 4 + 9000 * 0.2 + 100 * 20) / 1e6, abs=1e-4)
    assert main(["--root", str(tmp_path), "--deliveries"]) == 0
    printed = capsys.readouterr().out
    assert "wall clock 12m30s" in printed and "question" in printed and "90%" in printed


def test_a_run_whose_stages_were_started_one_by_one_under_one_id_is_one_delivery_from_its_first_start(tmp_path):
    """The in-house baseline of 2026-11-29: the calibration starts each stage as its own room run with the same id, so
    `runs.jsonl` has a line per stage and `run.json` the last one. The last stage's start had become the run's: the
    table showed a 10 s run of check and write, and the question, triage and extract turns in an 'earlier' run."""
    from modeler_agents.usage_report import deliveries

    free = {"input_tokens": 4000, "output_tokens": 300}
    stages = [("question", "06:40:00", "06:42:00"), ("extract", "06:42:00", "06:51:00"), ("write", "06:51:17", "06:51:29")]
    _room(tmp_path, runs=[{"run_id": "calibration-1", "started_at": f"2026-11-29T{a}+00:00",
                           "finished_at": f"2026-11-29T{b}+00:00", "state": "done", "actor": "user:calibration"}
                          for _s, a, b in stages],
          turns=[_turn(f"2026-11-29T{a[:-2]}30+00:00", s, "qwen-coder", free, 1000) for s, a, _b in stages])
    (row,) = deliveries(tmp_path)
    assert (row["run_id"], row["started_at"], row["wall_seconds"]) == ("calibration-1", "2026-11-29T06:40:00+00:00", 689)
    assert [s["stage"] for s in row["stages"]] == ["question", "extract", "write"]


def test_the_loop_records_how_long_each_model_call_took():
    from modeler_agents.llm import ChatResult, run_tool_loop

    class Model:
        provider, model = "litellm", "qwen-coder"

        def complete(self, messages, tools):
            return ChatResult(content="done", tool_calls=(), finish_reason="stop", model="qwen-coder",
                              usage={"input_tokens": 5, "output_tokens": 1})
    steps: list[dict] = []
    run_tool_loop(Model(), system="s", user="u", tools=[], log_step=steps.append)
    (turn,) = [s for s in steps if s["type"] == "model_turn"]
    assert isinstance(turn["ms"], int) and turn["ms"] >= 0
