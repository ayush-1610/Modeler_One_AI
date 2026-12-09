"""What the agents' runs have used, read from the run records the server keeps, to choose the model they move to (the
owner, 2026-11-10: "I need to know what all usage and all tokens we are processing, inputs, outputs, so that I can
correctly pick the model").

Every agent run is recorded under ``<root>/<tenant>/agent_runs/<run_id>/``: ``run.json`` (the run's totals) and
``steps.jsonl`` (each model turn with the tokens the provider reported). From them, per agent: how many runs, how many
turns, the input and output tokens of a run, the largest single turn (the context a model must hold), the busiest
minute (against a provider's tokens-per-minute quota), and what each run would cost on each Claude model at the list
prices below, without and with prompt caching.

How caching is estimated: the agents resend the whole conversation on every turn (`llm.run_tool_loop`), so with the
conversation cached each turn pays the cache-read price for what the previous turn already sent and the cache-write
price only for what is new. Conversations are told apart by their turn numbers (a turn 1 starts one); the system
prompt and tool list a run's conversations share are counted as read after the first. An estimate: the real figure
needs the cache breakpoints in the requests.

The tokens are those of the model that ran: for the in-house model (qwen3-coder behind LiteLLM) Claude's tokenizer
counts the same text differently, and Claude's thinking is billed as output, so the output there is a floor. A run on
Claude records its cache's reads and writes, and its cost is computed from them instead of estimated. Re-baseline with the provider's
token counting once a key exists. Read-only: nothing is written.

    uv run python -m modeler_agents.usage_report --root ~/modeler-data/read-root [--since 2026-10-01] [--json]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

# USD per million tokens: input, 5-minute cache write, cache read, output. Anthropic's first-party list prices, read
# 2026-11-10 from platform.claude.com/docs/en/about-claude/pricing. Amazon Bedrock prices its own (aws.amazon.com/bedrock
# /pricing; a regional endpoint costs 10 % more than the global one).
PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 5.00, 0.20, 20.00),
    "claude-sonnet-5-5": (2.00, 2.50, 0.10, 10.00),
    "claude-haiku-5-5": (0.10, 0.125, 0.01, 0.50),
}
HAIKU_LONG = (0.50, 0.625, 0.05, 2.50)        # Claude Haiku 5.5 when a prompt is over 100,000 tokens
HAIKU_LONG_AT = 100_000

# What one Data room delivery of ten files takes on Claude, per agent: (calls, input tokens sent uncached, written to
# the prompt cache, read from it, output tokens). Measured on the calibration run of 2026-11-29 (decision D2; the
# made-up Exampleamide delivery; the "Claude demo" preset, Opus 5.5 for A8 and Sonnet 5.5 for the rest; $0.67, 58 of 60
# right; `_platform/calibration/20261129T080841Z-claude-demo` on the server). Claude's own counts: its output includes
# its thinking, and the loop's caching is in the reads. They replace Nemotron Ultra's counts of 2026-11-24 (A8 alone
# 510,000 input and 86,000 output tokens, output × 1.5 for thinking, 60 % read from the cache), which put the same
# delivery at $3.90. One delivery of small files (a 2-page synopsis, tables of 6 to 24 rows): to measure again on a
# delivery of real size (the validation set, `validation/`).
DELIVERY_CLAUDE: dict[str, tuple[int, int, int, int, int]] = {
    "A6": (2, 6, 8_629, 5_807, 2_725), "A7": (20, 60, 12_126, 31_256, 4_316), "A8": (21, 60, 32_384, 129_112, 13_598),
    "A9": (14, 42, 7_381, 17_240, 2_332), "A10": (2, 6, 6_638, 3_995, 2_614),
}
# each agent's (input, output) tokens of that delivery: the agents' shares of a run (`dataroom.cost`)
DELIVERY_TOKENS: dict[str, tuple[int, int]] = {a: (u + w + r, o) for a, (_c, u, w, r, o) in DELIVERY_CLAUDE.items()}
_SENT = sum(i for i, _o in DELIVERY_TOKENS.values())
# of the input: (uncached, read from the cache, written to it), as that run measured it
CACHE_SHARE: tuple[float, float, float] = tuple(sum(t[k] for t in DELIVERY_CLAUDE.values()) / _SENT for k in (1, 3, 2))


def claude_price_id(model: str) -> str | None:
    """The first-party price key of a Claude model id, on the Claude API or on Bedrock ("anthropic.claude-…")."""
    bare = model.removeprefix("anthropic.")
    return bare if bare in PRICES else None


def estimate_delivery_usd(models: dict[str, str]) -> float:
    """The estimated cost in dollars of one ten-file delivery when each Data room agent (A6 … A10) runs on the given
    model id: each agent's tokens as the Claude calibration measured them (`DELIVERY_CLAUDE`), at that model's list
    prices; an agent on a model with no price (a free or in-house one) costs nothing here."""
    total = 0.0
    for agent, (_calls, uncached, written, read, out) in DELIVERY_CLAUDE.items():
        price = PRICES.get(claude_price_id(models.get(agent, "")) or "")
        if price is None:
            continue
        p_in, p_write, p_read, p_out = price
        total += (uncached * p_in + written * p_write + read * p_read + out * p_out) / 1e6
    return round(total, 2)


@dataclass
class Turn:
    at: datetime | None
    turn: int
    input_tokens: int                     # everything the turn sent: uncached, written to and read from the cache
    output_tokens: int
    cache_write: int = 0                  # as the provider reported them (Claude); 0 where it reports none
    cache_read: int = 0
    cached: bool = False                  # the provider reported its cache: the cost is computed from it, not estimated
    ms: int = 0                           # how long the model took to answer, retries included (recorded from 2026-11-28)
    model: str = ""                       # the model that answered this turn (in a chain, not always the run's first)
    spent_usd: float = 0.0                # what the call cost: a paid model's list price, 0 for a free or in-house one


@dataclass
class Run:
    run_id: str
    agent: str
    model: str
    status: str
    started_at: datetime | None
    turns: list[Turn] = field(default_factory=list)
    tenant: str = ""
    project: str | None = None
    started_by: str | None = None         # the person whose action started it (recorded from 2026-11-10)

    @property
    def input_tokens(self) -> int:
        return sum(t.input_tokens for t in self.turns)

    @property
    def output_tokens(self) -> int:
        return sum(t.output_tokens for t in self.turns)

    @property
    def cache_read(self) -> int:
        return sum(t.cache_read for t in self.turns)

    @property
    def model_seconds(self) -> float:
        return sum(t.ms for t in self.turns) / 1000

    @property
    def spent_usd(self) -> float:
        return sum(t.spent_usd for t in self.turns)


def _time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def read_runs(root: Path, since: datetime | None = None, *, code_runs: bool = False) -> list[Run]:
    """Every recorded run under `root` with its model turns; the code-only runs (no turns) only with `code_runs`."""
    runs = []
    for record_path in sorted(root.glob("*/agent_runs/*/run.json")):
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        started = _time(record.get("started_at"))
        if since and started and started < since:
            continue
        run = Run(record.get("run_id", record_path.parent.name), str(record.get("agent", "?")),
                  str(record.get("model", "?")), str(record.get("status", "?")), started,
                  tenant=record_path.parts[-4], project=record.get("project_id"), started_by=record.get("started_by"))
        steps = record_path.parent / "steps.jsonl"
        lines = steps.read_text(encoding="utf-8").splitlines() if steps.exists() else []
        for line in lines:
            try:
                step = json.loads(line)
            except ValueError:
                continue
            usage = step.get("usage") or {}
            if step.get("kind") != "model_turn" or not usage:
                continue
            content = step.get("content") or {}
            run.turns.append(_turn(step.get("at"), content, usage, content.get("model") or run.model))
        if run.turns or code_runs:
            runs.append(run)
    return runs + room_runs(root, since)


def _turn(at: Any, step: dict[str, Any], usage: dict[str, Any], model: str) -> Turn:
    write, read = int(usage.get("cache_creation_input_tokens") or 0), int(usage.get("cache_read_input_tokens") or 0)
    return Turn(_time(at), int(step.get("turn") or 0), int(usage.get("input_tokens") or 0) + write + read,
                int(usage.get("output_tokens") or 0), write, read, "cache_creation_input_tokens" in usage,
                ms=int(step.get("ms") or 0), model=str(model or ""), spent_usd=spent_usd(str(model or ""), usage))


ROOM_STATUS = {"done": "COMPLETED", "running": "RUNNING", "paused": "PAUSED", "failed": "FAILED"}


def room_runs(root: Path, since: datetime | None = None) -> list[Run]:
    """The Data room's agent turns (A6 to A10) as runs, one per Data room run and stage (plan 2026-11-28, phase 0: one
    log for every agent). They are recorded apart from `agent_runs/`, each turn in the room's `agent_steps.jsonl` with its
    stage, file and usage; a turn belongs to the room's latest run started before it (`runs.jsonl`, `run.json`)."""
    from modeler_agents.dataroom.run import RUN_STAGES

    agent_of = {sid: agent for sid, _label, agent in RUN_STAGES if agent}
    out: list[Run] = []
    for steps_path in sorted(root.glob("*/projects/*/dataroom/agent_steps.jsonl")):
        room = steps_path.parent
        tenant, project = steps_path.parts[-5], steps_path.parts[-3]
        starts = _room_starts(room)
        grouped: dict[tuple[str, str], Run] = {}
        for line in steps_path.read_text(encoding="utf-8").splitlines():
            try:
                step = json.loads(line)
            except ValueError:
                continue
            usage = step.get("usage") or {}
            if step.get("type") != "model_turn" or not usage:
                continue
            at = _time(step.get("at"))
            run_id, state, actor = _room_run_at(starts, at)
            stage = str(step.get("stage") or "?")
            key = (run_id, stage)
            if key not in grouped:
                grouped[key] = Run(f"{run_id}/{stage}", agent_of.get(stage.split(".", 1)[0], stage), str(step.get("model") or "?"),
                                   ROOM_STATUS.get(state, state.upper() or "?"), at, tenant=tenant, project=project,
                                   started_by=actor)
            grouped[key].turns.append(_turn(step.get("at"), step, usage, str(step.get("model") or "")))
        for run in grouped.values():
            if since and run.started_at and run.started_at.replace(tzinfo=None) < since.replace(tzinfo=None):
                continue
            out.append(run)
    return out


def _room_starts(room: Path) -> list[tuple[datetime, str, str, str | None]]:
    """(started, run id, state, who started it) of each of the room's runs, oldest first."""
    starts = [(t, rid, str(r.get("state") or ""), r.get("actor")) for rid, r in _room_rows(room).items()
              if (t := _time(r.get("started_at"))) is not None]
    return sorted(starts, key=lambda s: s[0])


def _room_rows(room: Path) -> dict[str, dict[str, Any]]:
    """Each of the room's runs by id: `runs.jsonl` keeps a line per finish or pause (a run's last line says its state
    and end), `run.json` the run in progress. A run starts at the earliest start any of its lines records: a caller that
    runs the stages one by one under one id (the calibration, `run_id=`) writes a line, and a new `run.json`, per stage.
    The latest one's start had replaced the run's (the in-house baseline of 2026-11-29: the run shown as starting at its
    last stage, 10 s long, and its first four stages' turns put in an 'earlier' run)."""
    rows: dict[str, dict[str, Any]] = {}

    def merge(row: dict[str, Any]) -> None:
        known = rows.get(row["run_id"], {})
        starts = [s for s in (known.get("started_at"), row.get("started_at")) if _time(s) is not None]
        rows[row["run_id"]] = {**known, **row, "started_at": min(starts, key=_time) if starts else None}

    history = room / "runs.jsonl"
    for line in history.read_text(encoding="utf-8").splitlines() if history.exists() else []:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("run_id"):
            merge(row)
    live = room / "run.json"
    if live.exists():
        try:
            row = json.loads(live.read_text(encoding="utf-8"))
            if row.get("run_id"):
                merge(row)
        except ValueError:
            pass
    return rows


def _room_run_at(starts: list[tuple[datetime, str, str, str | None]], at: datetime | None) -> tuple[str, str, str | None]:
    """The room run a turn at `at` belongs to: the latest one started before it (turns before any recorded run: 'earlier')."""
    found = None
    for started, run_id, state, actor in starts:
        if at is None or started <= at:
            found = (run_id, state, actor)
    return found or ("earlier", "", None)


def _prices(model: str, prompt: int) -> tuple[float, float, float, float]:
    return HAIKU_LONG if model == "claude-haiku-5-5" and prompt > HAIKU_LONG_AT else PRICES[model]


DEAREST = "claude-opus-5-5"        # what a paid model this table does not price is priced at: a cap is never passed unseen


def price_key(model: str) -> str | None:
    """The `PRICES` entry a provider's model id is priced at ("anthropic.claude-opus-5-5" on Bedrock, "claude-opus-5-5"
    on the direct API, a dated or regional id holding either), or None for a model the table does not price."""
    lowered = model.lower()
    return next((key for key in PRICES if key in lowered), None)


def spent_usd(model: str, usage: dict[str, Any]) -> float:
    """What one call actually cost: a Claude model's list price (`call_cost`), 0 for a model the table does not price
    (the free services and the in-house model). Not for the paid caps, which price an unknown paid model as the
    dearest (`call_cost`)."""
    return call_cost(model, usage) if price_key(model) else 0.0


def call_cost(model: str, usage: dict[str, Any]) -> float:
    """One model call's cost in USD at list prices, from the usage its provider reported: the uncached input, the cache's
    writes and reads (Claude reports them; `input_tokens` excludes them) and the output, thinking included. A model the
    table does not price is priced as `DEAREST`. The same prices as the usage page (`cost`), for one call."""
    key = price_key(model) or DEAREST
    uncached, write, read = (int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                              "cache_read_input_tokens"))
    p_in, p_write, p_read, p_out = _prices(key, uncached + write + read)
    return (uncached * p_in + write * p_write + read * p_read + int(usage.get("output_tokens") or 0) * p_out) / 1e6


def cost(run: Run, model: str, *, cached: bool) -> float:
    """The run's cost in USD on `model` at list prices, its conversations cached or not."""
    total = 0.0
    if not cached:
        for t in run.turns:
            p_in, _w, _r, p_out = _prices(model, t.input_tokens)
            total += t.input_tokens * p_in + t.output_tokens * p_out
        return total / 1e6
    if run.turns and all(t.cached for t in run.turns):
        # Claude reported its cache: the cost is its own reads and writes, not an estimate
        for t in run.turns:
            _p_in, p_write, p_read, p_out = _prices(model, t.input_tokens)
            total += ((t.input_tokens - t.cache_write - t.cache_read) * _p_in + t.cache_write * p_write
                      + t.cache_read * p_read + t.output_tokens * p_out)
        return total / 1e6
    # each conversation's last input, so a turn reads what its conversation sent before (see the module's note)
    open_: list[tuple[int, int]] = []            # (last turn number, last input) of each open conversation
    shared = min((t.input_tokens for t in run.turns if t.turn <= 1), default=0)   # the prefix every conversation sends
    started = False
    for t in run.turns:
        _p_in, p_write, p_read, p_out = _prices(model, t.input_tokens)
        if t.turn <= 1 or not open_:
            read = shared if started else 0
            started = True
            open_.append((t.turn, t.input_tokens))
        else:
            fits = [i for i, (n, last) in enumerate(open_) if n == t.turn - 1 and last <= t.input_tokens]
            i = max(fits, key=lambda j: open_[j][1]) if fits else max(range(len(open_)), key=lambda j: open_[j][1])
            read = min(open_[i][1], t.input_tokens)
            open_[i] = (t.turn, t.input_tokens)
        total += read * p_read + (t.input_tokens - read) * p_write + t.output_tokens * p_out
    return total / 1e6


def _busiest_minute(runs: list[Run]) -> tuple[int, int]:
    """The most input and output tokens sent within any 60 seconds, across all runs (turns stamped when they ended)."""
    turns = sorted((t for r in runs for t in r.turns if t.at), key=lambda t: t.at)   # type: ignore[arg-type,return-value]
    best_in = best_out = 0
    lo = 0
    window_in = window_out = 0
    for hi, t in enumerate(turns):
        window_in += t.input_tokens
        window_out += t.output_tokens
        while (t.at - turns[lo].at).total_seconds() > 60:  # type: ignore[operator]
            window_in -= turns[lo].input_tokens
            window_out -= turns[lo].output_tokens
            lo += 1
        best_in, best_out = max(best_in, window_in), max(best_out, window_out)
    return best_in, best_out


def _stats(values: list[int]) -> dict[str, int]:
    ordered = sorted(values)
    return {"median": int(statistics.median(ordered)), "p90": ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))],
            "max": ordered[-1]} if ordered else {"median": 0, "p90": 0, "max": 0}


def report(runs: list[Run]) -> dict[str, Any]:
    by_agent: dict[str, list[Run]] = defaultdict(list)
    for run in runs:
        by_agent[run.agent].append(run)
    agents = {}
    for agent, group in sorted(by_agent.items()):
        agents[agent] = {
            "runs": len(group),
            "models": sorted({r.model for r in group}),
            "statuses": {s: sum(1 for r in group if r.status == s) for s in sorted({r.status for r in group})},
            "turns_per_run": _stats([len(r.turns) for r in group]),
            "input_tokens_per_run": _stats([r.input_tokens for r in group]),
            "output_tokens_per_run": _stats([r.output_tokens for r in group]),
            "largest_turn_input": max(t.input_tokens for r in group for t in r.turns),
            "total_input_tokens": sum(r.input_tokens for r in group),
            "total_output_tokens": sum(r.output_tokens for r in group),
            "usd_per_run_median": {m: {"uncached": round(statistics.median(cost(r, m, cached=False) for r in group), 4),
                                       "cached": round(statistics.median(cost(r, m, cached=True) for r in group), 4)}
                                   for m in PRICES},
            "usd_total": {m: {"uncached": round(sum(cost(r, m, cached=False) for r in group), 4),
                              "cached": round(sum(cost(r, m, cached=True) for r in group), 4)} for m in PRICES},
        }
    stamps = [r.started_at for r in runs if r.started_at]
    busiest_in, busiest_out = _busiest_minute(runs)
    return {"runs": len(runs), "from": min(stamps).isoformat() if stamps else None,
            "to": max(stamps).isoformat() if stamps else None, "busiest_minute": {"input_tokens": busiest_in,
                                                                                  "output_tokens": busiest_out},
            "agents": agents, "prices_usd_per_mtok": {m: dict(zip(("input", "cache_write_5m", "cache_read", "output"), p,
                                                                   strict=True)) for m, p in PRICES.items()}}


BASELINE_MODEL = "claude-opus-5-5"     # what the baseline also prices every delivery at, for one comparable figure


def deliveries(root: Path, since: datetime | None = None) -> list[dict[str, Any]]:
    """Phase 0's baseline (plan 2026-11-28): each Data room run with its wall-clock time and, per stage, the model calls,
    the time the models took, the tokens, the share of input read from the prompt cache, what it actually cost and what
    it would cost on Claude Opus 5.5 with its conversations cached. Newest first."""
    runs = room_runs(root, since)
    by_delivery: dict[tuple[str, str, str], list[Run]] = defaultdict(list)
    for run in runs:
        by_delivery[(run.tenant, run.project or "", run.run_id.split("/", 1)[0])].append(run)
    rows = []
    for (tenant, project, run_id), group in by_delivery.items():
        record = _room_rows(root / tenant / "projects" / project / "dataroom").get(run_id, {})
        started, finished = _time(record.get("started_at")), _time(record.get("finished_at"))
        stages = [_usage_row(r.run_id.split("/", 1)[1], r.agent, [r]) for r in sorted(group, key=_stage_order)]
        rows.append({"tenant": tenant, "project": project, "run_id": run_id, "state": record.get("state") or "?",
                     "started_at": started.isoformat() if started else None,
                     "finished_at": finished.isoformat() if finished else None,
                     "wall_seconds": round((finished - started).total_seconds()) if started and finished else None,
                     "stages": stages, "total": _usage_row("total", "", group)})
    return sorted(rows, key=lambda r: r["started_at"] or "", reverse=True)


def _stage_order(run: Run) -> int:
    from modeler_agents.dataroom.run import RUN_STAGES

    order = [sid for sid, _l, _a in RUN_STAGES]
    stage = run.run_id.split("/", 1)[1]
    return order.index(stage) if stage in order else len(order)


def _usage_row(stage: str, agent: str, runs: list[Run]) -> dict[str, Any]:
    turns = [t for r in runs for t in r.turns]
    sent = sum(t.input_tokens for t in turns)
    return {"stage": stage, "agent": agent, "calls": len(turns), "model_seconds": round(sum(t.ms for t in turns) / 1000, 1),
            "input_tokens": sent, "output_tokens": sum(t.output_tokens for t in turns),
            "cache_read_share": round(sum(t.cache_read for t in turns) / sent, 3) if sent else 0.0,
            "spent_usd": round(sum(t.spent_usd for t in turns), 4),
            "as_if_usd": round(sum(cost(r, BASELINE_MODEL, cached=True) for r in runs), 4),
            "models": sorted({t.model for t in turns if t.model})}


def _duration(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes}m{rest:02d}s" if minutes else f"{rest}s"


def _deliveries_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No Data room runs with model turns."
    lines = [(f"Data room deliveries: {len(rows)} runs (phase 0 baseline). 'as if' = on {BASELINE_MODEL}, conversations "
              "cached; model time counts each call (retries included); wall clock includes any pause."), ""]
    head = f"  {'stage':<10}{'agent':<6}{'calls':>6}{'model time':>12}{'input':>12}{'output':>10}{'cache':>8}{'spent':>10}{'as if':>10}"
    for d in rows:
        lines += [(f"{d['tenant']}/{d['project']}  run {d['run_id']}  {d['started_at'] or '?'}  {d['state']}  "
                   f"wall clock {_duration(d['wall_seconds'])}"), head]
        for r in [*d["stages"], d["total"]]:
            lines.append(f"  {r['stage']:<10}{r['agent']:<6}{r['calls']:>6}{_duration(r['model_seconds']):>12}"
                         f"{r['input_tokens']:>12,}{r['output_tokens']:>10,}{r['cache_read_share']:>8.0%}"
                         f"{r['spent_usd']:>10.2f}{r['as_if_usd']:>10.2f}")
        lines.append(f"  models: {', '.join(d['total']['models']) or '?'}")
        lines.append("")
    return "\n".join(lines)


def _table(data: dict[str, Any]) -> str:
    lines = [f"{data['runs']} runs with model turns, {data['from'] or '?'} to {data['to'] or '?'}",
             (f"busiest minute: {data['busiest_minute']['input_tokens']:,} input and "
              f"{data['busiest_minute']['output_tokens']:,} output tokens"), ""]
    for agent, a in data["agents"].items():
        t, i, o = a["turns_per_run"], a["input_tokens_per_run"], a["output_tokens_per_run"]
        lines += [f"{agent}  ({a['runs']} runs; {', '.join(a['models'])}; "
                  + ", ".join(f"{k} {v}" for k, v in a["statuses"].items()) + ")",
                  f"  turns per run       median {t['median']}, p90 {t['p90']}, max {t['max']}",
                  f"  input per run       median {i['median']:,}, p90 {i['p90']:,}, max {i['max']:,} tokens",
                  f"  output per run      median {o['median']:,}, p90 {o['p90']:,}, max {o['max']:,} tokens",
                  f"  largest turn        {a['largest_turn_input']:,} input tokens",
                  f"  all runs            {a['total_input_tokens']:,} input, {a['total_output_tokens']:,} output",
                  "  USD per run (median)  " + "; ".join(f"{m}: {c['uncached']:.3f} uncached, {c['cached']:.3f} cached"
                                                         for m, c in a["usd_per_run_median"].items()),
                  "  USD all runs          " + "; ".join(f"{m}: {c['uncached']:.2f} uncached, {c['cached']:.2f} cached"
                                                         for m, c in a["usd_total"].items()), ""]
    lines.append("Tokens are the current model's; Claude's tokenizer and thinking change them (see the module's note).")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="What the agents' recorded runs used, and what they would cost.")
    parser.add_argument("--root", required=True, help="the project store root (on the server: ~/modeler-data/read-root)")
    parser.add_argument("--since", help="only runs started on or after this date (YYYY-MM-DD)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--deliveries", action="store_true",
                        help="phase 0's baseline: each Data room run, per stage (calls, model time, tokens, cache, cost)")
    args = parser.parse_args(argv)
    root = Path(args.root)
    # an unset variable passes "" (the current folder): say so rather than print a report of nothing
    if not args.root.strip() or not root.is_dir():
        print(f"no project store at {args.root!r}: give its folder (on the server, ~/modeler-data/read-root; "
              "$MODELER_READ_ROOT is set only inside the deploy scripts)", file=sys.stderr)
        return 2
    if not any(root.glob("*/agent_runs/*/run.json")) and not any(root.glob("*/projects/*/dataroom/agent_steps.jsonl")):
        print(f"{root} holds no agent runs (<tenant>/agent_runs/<run>/run.json, or a Data room's agent_steps.jsonl): is it "
              "the project store?", file=sys.stderr)
        return 2
    since = datetime.fromisoformat(args.since).replace(tzinfo=None) if args.since else None
    if args.deliveries:
        rows = deliveries(root, since)
        print(json.dumps(rows, indent=2) if args.json else _deliveries_table(rows))
        return 0
    runs = read_runs(root)
    if since:
        runs = [r for r in runs if not r.started_at or r.started_at.replace(tzinfo=None) >= since]
    data = report(runs)
    print(json.dumps(data, indent=2) if args.json else _table(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
