"""The paid models' spend (plan 2026-11-24 §2.4; the owner's decision D3): one call priced at list prices as the usage
page prices runs, the guard in front of a paid model, and the estimate a paid Data room run shows before it starts. No
model is called."""

from __future__ import annotations

import pytest

from modeler_agents.dataroom.cost import SHARES, estimate, files_to_do
from modeler_agents.llm import ChatResult
from modeler_agents.spend import BudgetCapReached, SpendBudget, guard_paid, uses_paid
from modeler_agents.usage_report import call_cost, price_key

pytestmark = pytest.mark.req("T-20")

PAID = ("bedrock", "anthropic")


def test_a_call_is_priced_at_its_models_list_price_with_the_cache_as_claude_reports_it():
    assert price_key("anthropic.claude-opus-5-5") == "claude-opus-5-5"           # Bedrock's id
    assert price_key("claude-sonnet-5-5-20261101") == "claude-sonnet-5-5"        # the direct API's, dated
    assert price_key("nvidia/nemotron-3-ultra") is None
    usage = {"input_tokens": 100_000, "cache_creation_input_tokens": 200_000, "cache_read_input_tokens": 1_000_000,
             "output_tokens": 10_000}
    # Opus 5.5: $4 input, $5 cache write, $0.20 cache read, $20 output, a million tokens
    assert call_cost("anthropic.claude-opus-5-5", usage) == pytest.approx(0.4 + 1.0 + 0.2 + 0.2)
    assert call_cost("some-new-paid-model", {"input_tokens": 1_000_000}) == pytest.approx(4.0)   # priced as the dearest


class _Model:
    def __init__(self, provider: str, model: str = "anthropic.claude-opus-5-5"):
        self.provider, self.model, self.calls, self.fail_fast = provider, model, 0, False

    def complete(self, messages, tools):
        self.calls += 1
        return ChatResult(content="ok", tool_calls=(), finish_reason="stop", usage={"input_tokens": 250_000},
                          model=self.model)


def test_the_guard_refuses_a_paid_call_at_the_cap_and_records_each_call():
    rows = []
    budget = SpendBudget(run_cap=2, month_cap=90, record=rows.append)
    inner = _Model("bedrock")
    guarded = guard_paid(inner, budget, PAID, "A8")
    guarded.fail_fast = True                          # what a chain sets reaches the model itself
    assert inner.fail_fast and guarded.provider == "bedrock" and uses_paid(guarded, PAID)
    guarded.complete([], [])
    guarded.complete([], [])
    with pytest.raises(BudgetCapReached) as reached:
        guarded.complete([], [])
    assert inner.calls == 2 and reached.value.scope == "run" and reached.value.cap == 2
    assert [r["usd"] for r in rows] == [1.0, 1.0] and rows[0]["agent"] == "A8" and rows[0]["input_tokens"] == 250_000
    month = SpendBudget(run_cap=10, month_cap=90, month_spent=lambda: 95.0)
    with pytest.raises(BudgetCapReached) as over:
        guard_paid(_Model("anthropic", "claude-opus-5-5"), month, PAID).complete([], [])
    assert over.value.scope == "month" and "this month's $90 limit" in over.value.said
    free = _Model("groq", "openai/gpt-oss-120b")
    assert guard_paid(free, month, PAID) is free and not uses_paid(free, PAID)


def test_every_agents_paid_calls_are_metered_once_and_a_run_moves_them_behind_its_cap():
    # every agent's paid model is metered with no cap (A1 … A5 only warn); the Data room's run moves the same guard
    # behind its own budget, so each call is recorded once, on the run's budget
    metered, capped = [], []
    meter = SpendBudget(run_cap=None, month_cap=None, record=metered.append)
    inner = _Model("anthropic", "claude-opus-5-5")
    guarded = guard_paid(inner, meter, PAID, "A2")
    for _ in range(3):
        guarded.complete([], [])                       # no cap: never refused
    assert len(metered) == 3 and metered[0]["agent"] == "A2"
    run = SpendBudget(run_cap=10, month_cap=90, record=capped.append)
    assert guard_paid(guarded, run, PAID, "A8") is guarded and guarded.inner is inner
    guarded.complete([], [])
    assert len(metered) == 3 and [r["agent"] for r in capped] == ["A8"] and run.run_spent == pytest.approx(1.0)


# the slot stage's calibration with nothing in it: the tests below this one's own arithmetic count the other stages only
_NO_SLOTS = {"date": "-", "model": "-", "delivery": "-", "files": 1, "slot_agents": {"calls": 0, "input_tokens": 0, "output_tokens": 0,
             "seconds": 0}, "public_lookups": {"count": 0, "calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0}}


def test_a_paid_runs_estimate_follows_the_measured_ratios_and_prices_only_the_paid_agents():
    """Recalibrated on Claude's calibration run of 2026-11-29 (`usage_report.DELIVERY_CLAUDE`): the delivery the guard
    put at $3.70 to $5.01 cost $0.67."""
    from modeler_agents.usage_report import CACHE_SHARE

    # ten files of 40,000 characters (10,000 tokens each) on Claude Opus 5.5
    files = [(f"f{i}.pdf", 40_000) for i in range(10)]
    opus = {a: ("bedrock", "anthropic.claude-opus-5-5") for a in ("A6", "A7", "A8", "A9", "A10")}
    got = estimate(files, opus, PAID, calibration=_NO_SLOTS)
    assert got["paid"] and (got["calls_low"], got["calls_high"]) == (60, 100)
    # 6 to 10 calls a file, each 4,300 tokens of instructions and half the file's 10,000 tokens
    assert (got["input_tokens_low"], got["input_tokens_high"]) == (558_000, 930_000)
    assert (got["output_tokens_low"], got["output_tokens_high"]) == (26_000, 60_000)
    # a token sent as Claude's cache took it: 74 % read at $0.20, 26 % written at $5 (Opus), about $1.47 a million
    sent = CACHE_SHARE[0] * 4 + CACHE_SHARE[1] * 0.20 + CACHE_SHARE[2] * 5
    assert 1.4 < sent < 1.5 and sum(CACHE_SHARE) == pytest.approx(1.0)
    assert (got["usd_low"], got["usd_high"]) == (pytest.approx(1.34), pytest.approx(2.57))
    assert got["usd"] == pytest.approx((got["usd_low"] + got["usd_high"]) / 2, abs=0.01)
    # only the extractor on a paid model: its measured share of the input and of the output (`DELIVERY_TOKENS`)
    share_in, share_out = SHARES["A8"]
    assert 0.6 < share_in < 0.65 and sum(s for s, _o in SHARES.values()) == pytest.approx(1.0)
    mixed = {**{a: ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b") for a in opus}, "A8": opus["A8"]}
    high = (share_in * got["input_tokens_high"] * sent + share_out * 60_000 * 20) / 1e6
    assert estimate(files, mixed, PAID, calibration=_NO_SLOTS)["usd_high"] == pytest.approx(high, abs=0.01)
    free = estimate(files, {a: ("litellm", "qwen-coder") for a in opus}, PAID, calibration=_NO_SLOTS)
    assert not free["paid"] and free["usd"] == 0.0
    # a very large file is read through the tools, a page at a time: its tokens are capped
    assert estimate([("big.pdf", 10_000_000)], opus, PAID, calibration=_NO_SLOTS)["input_tokens_high"] == round(10 * (4_300 + 20_000 / 2))


def test_the_presets_delivery_estimate_is_what_the_claude_calibration_cost():
    from modeler_agents.usage_report import estimate_delivery_usd

    demo = {a: "claude-sonnet-5-5" for a in ("A6", "A7", "A9", "A10")} | {"A8": "claude-opus-5-5"}
    assert estimate_delivery_usd(demo) == 0.67                         # the run's own $0.67 (it was $3.90)
    assert estimate_delivery_usd({a: "claude-opus-5-5" for a in demo}) == pytest.approx(0.89, abs=0.01)
    assert estimate_delivery_usd({**demo, "A8": "anthropic.claude-opus-5-5"}) == 0.67          # Bedrock's id
    assert estimate_delivery_usd({a: "qwen-coder" for a in demo}) == 0.0


def test_the_estimate_counts_only_the_files_still_to_read(tmp_path):
    from modeler_agents.dataroom import run_room
    from modeler_project.dataroom import DataRoomStore
    from modeler_project.dataroom.synthetic import delivery_zip, seed
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("Exampleamide delivery.zip", delivery_zip(), by="u")
    unread = files_to_do(store)                       # not read yet: each file's bytes stand for its characters
    assert len(unread) == 10 and all(chars > 0 for _p, chars in unread)
    run_room(store, chat_for=lambda agent: None, actor="u", stages=["read"], use_ocr=False, workers=1)
    read = dict(files_to_do(store))
    assert 0 < len(read) <= 10 and all(chars > 0 for chars in read.values())
    seed(store, by="test")                            # triage and extraction stored: nothing left to read …
    # … but the file the triage set aside: since T79 every file is read into its frozen reading, whatever the triage
    # says (the reading does not depend on the question; the triage only chooses what the project uses)
    assert [p for p, _c in files_to_do(store)] == ["Exampleamide delivery/Cover letter.txt"]
    assert next(f for f in store.files() if f.path.endswith("Cover letter.txt")).triage.purpose == "not_needed"


# --- the slot stage in the estimate (T59) ----------------------------------------------------------------------------

def _calibration(**over):
    """A calibration record shaped as a run writes it; the figures are test data, not a measurement."""
    base = {"date": "2026-01-01", "model": "test/model-1", "delivery": "test delivery", "files": 4, "characters": 100_000,
            "slot_agents": {"calls": 80, "input_tokens": 400_000, "output_tokens": 40_000, "seconds": 1_200.0},
            "public_lookups": {"count": 10, "pending": [], "calls": 30, "input_tokens": 50_000, "output_tokens": 5_000,
                               "seconds": 300.0}}
    return base | over


def test_the_estimate_counts_the_slot_stage_with_its_basis_from_the_recorded_calibration(tmp_path):
    from modeler_agents.dataroom import slot_calibration

    path = tmp_path / "cal.json"
    path.write_text(__import__("json").dumps(_calibration()), encoding="utf-8")
    cal = slot_calibration.load(path)
    opus = {a: ("bedrock", "anthropic.claude-opus-5-5") for a in ("A6", "A7", "A8", "A9", "A10", "A2")}
    files = [(f"f{i}.pdf", 40_000) for i in range(8)]
    without = estimate(files, opus, PAID, calibration=_NO_SLOTS)
    got = estimate(files, opus, PAID, calibration=cal)
    slots = got["slots"]
    # 8 files read where the calibration read 4: twice its calls, tokens and minutes; the lookups are as they were
    assert slots["calibrated"] and (slots["calls"], slots["input_tokens"], slots["output_tokens"]) == (160, 800_000, 80_000)
    assert slots["agent_minutes"] == 40.0 and slots["lookups"] == 10 and slots["lookup_minutes"] == 5.0
    assert slots["minutes"] == 45.0
    for said in ("2026-01-01", "test/model-1", "test delivery", "not finished", "pending by name"):
        assert said in slots["basis"]
    assert slots["basis"] in got["basis"]                                # the run's basis line carries it
    assert slots["usd"] > 0 and got["usd_high"] == pytest.approx(without["usd_high"] + slots["usd"], abs=0.01)


def test_the_slot_stage_is_not_priced_on_a_free_model_and_never_guessed_without_a_calibration(tmp_path, monkeypatch):
    from modeler_agents.dataroom import slot_calibration
    from modeler_agents.dataroom.cost import slot_stage

    free = {a: ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b") for a in ("A6", "A7", "A8", "A9", "A10", "A2")}
    got = estimate([("a.pdf", 4_000)], free, PAID, calibration=_calibration())
    assert got["slots"]["usd"] == 0.0 and got["slots"]["minutes"] > 0
    monkeypatch.setattr(slot_calibration, "PATH", tmp_path / "missing.json")
    unmeasured = slot_stage(5, free, PAID)
    assert unmeasured["calibrated"] is False and unmeasured["minutes"] is None and "not measured" in unmeasured["basis"]


@pytest.mark.skipif(__import__("modeler_agents.dataroom.slot_calibration", fromlist=["load"]).load() is None,
                    reason="no calibration run is recorded yet (T59 waits on the live run): the estimate then says 'not measured'")
def test_the_committed_calibration_is_a_recorded_run_and_its_figures_are_what_the_estimate_uses():
    from modeler_agents.dataroom import slot_calibration
    from modeler_agents.dataroom.cost import slot_stage

    cal = slot_calibration.load()
    assert cal["date"] and cal["model"] and cal["delivery"] and cal["files"] > 0
    got = slot_stage(cal["files"], {}, PAID)
    assert got["calls"] == cal["slot_agents"]["calls"] and got["input_tokens"] == cal["slot_agents"]["input_tokens"]
    assert got["agent_minutes"] == pytest.approx(cal["slot_agents"]["seconds"] / 60, abs=0.05)
    assert cal["date"] in got["basis"] and cal["model"] in got["basis"]
