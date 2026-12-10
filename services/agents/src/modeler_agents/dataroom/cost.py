"""What a Data room run is expected to cost on a paid model, said before it starts (plan 2026-11-24 §2.4, guard 3).

An estimate, from what the Claude calibration measured (2026-11-29: the made-up 10-file delivery on the "Claude demo"
preset, 59 model calls, 254,742 input and 25,585 output tokens, 74 % of the input read from the prompt cache, $0.67).
Per file the agents still have to read:
- **calls:** 6 to 10 (Claude made 5.9 a file; the high bound keeps room for a file read through its tools a page at a
  time, as Nemotron's 8.5 to 10 a file on 2026-11-24);
- **input:** each call sends the agent's instructions and tools (about `PROMPT_TOKENS`, 4,300 a call measured on Claude
  with files of about 150 tokens) and, on average, half of the file's text read so far: `calls × (PROMPT_TOKENS + T / 2)`,
  where T is the file's text in tokens, its characters / 4, at most `READ_CAP_TOKENS` (an agent reads a large file
  through its tools, a page at a time, never whole);
- **output:** 2,600 to 6,000 tokens (Claude wrote 2,559 a file, its thinking included; the high bound for files with
  more tables and facts than the calibration's small ones).

The input is priced as Claude's prompt cache took it (`usage_report.CACHE_SHARE`: about 74 % read at a tenth of the
price, 26 % written at 1.25 times it); only Claude is paid here (`PAID_PROVIDERS`). A file not read yet counts its bytes
as its characters (an overestimate for a PDF or a workbook, bounded by the cap). A file already extracted, or sorted as
not needed, is not read again (a re-run, a resumed run) and costs nothing.

The work is shared between the agents as the same run measured it (`usage_report.DELIVERY_TOKENS`, the presets'
estimate per delivery): of the input, A6 the question about 6 %, A7 sorting 17 %, A8 extraction 63 %, A9 checking 10 %,
A10 writing 4 %; of the output, likewise by its own split. Each agent's share is priced at its own model's list price
(`usage_report.PRICES`, the prices of the usage page; a model it does not price as the dearest). A free model's share
costs nothing. Until 2026-11-29 the estimate came from Nemotron's counts (8.5 to 10 calls and 9,000 to 13,000 output
tokens × 1.5 a file, no cache): $3.70 to $5.01 for the delivery that cost $0.67.
"""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Mapping
from typing import Any

from modeler_agents.dataroom import slot_calibration
from modeler_agents.slots.verify import CHECK_LIMIT_S, LOOKUP_LIMIT_S
from modeler_agents.usage_report import CACHE_SHARE, DEAREST, DELIVERY_TOKENS, PRICES, price_key
from modeler_project.dataroom.store import DataRoomStore

CALLS_PER_FILE = (6.0, 10.0)
PROMPT_TOKENS = 4_300
READ_CAP_TOKENS = 20_000
OUTPUT_PER_FILE = (2_600, 6_000)
CHARS_PER_TOKEN = 4
# each agent's share of a delivery's (input, output) tokens, as measured
SHARES: dict[str, tuple[float, float]] = {
    agent: (tokens_in / sum(i for i, _o in DELIVERY_TOKENS.values()), tokens_out / sum(o for _i, o in DELIVERY_TOKENS.values()))
    for agent, (tokens_in, tokens_out) in DELIVERY_TOKENS.items()}


def files_to_do(store: DataRoomStore) -> list[tuple[str, int]]:
    """Each file the agents still have to read, with its text's characters (a file not read yet: its bytes)."""
    from modeler_intake.room import document_text, expand_uploads

    read = {f.sha256: f for f in store.files()}
    expanded, _unreadable = expand_uploads([(u["name"], store.upload_bytes(u["sha256"])) for u in store.uploads()])
    out: list[tuple[str, int]] = []
    seen: set[str] = set()
    for path, data in expanded:
        sha = hashlib.sha256(data).hexdigest()
        if sha in seen:
            continue
        seen.add(sha)
        f = read.get(sha)
        if f is None:
            out.append((path, len(data)))
            continue
        if f.duplicate_of or f.same_content_as or f.state not in ("read", "partly_read"):
            continue
        if store.extraction(sha) is not None or (f.triage is not None and f.triage.purpose != "used"):
            continue
        doc = store.doc(sha)
        chars = sum(len(line) for _part, lines in document_text(doc) for line in lines) if doc is not None else len(data)
        out.append((f.path, chars))
    return out


def _paid_usd(model: tuple[str, str], paid: Collection[str], input_tokens: float, output_tokens: float) -> float:
    """What `input_tokens` and `output_tokens` cost on `model` (provider, id): nothing when it is not a paid provider."""
    if model[0] not in paid:
        return 0.0
    p_in, p_write, p_read, p_out = PRICES[price_key(model[1]) or DEAREST]
    uncached, read, written = CACHE_SHARE
    return (input_tokens * (uncached * p_in + read * p_read + written * p_write) + output_tokens * p_out) / 1e6


def slot_stage(pool_files: int, models: Mapping[str, tuple[str, str]], paid: Collection[str],
               calibration: dict[str, Any] | None = None) -> dict[str, Any]:
    """The slot stage's share of the estimate (T59): the five slot agents over `pool_files` files on A8's model, then the
    verifier's public lookups on A2's, each figure read from the recorded calibration run (`slot_calibration`), with the
    time limits the public checks run under. Not calibrated: it says so and counts nothing."""
    cal = calibration if calibration is not None else slot_calibration.load()
    if cal is None:
        return {"calibrated": False, "files": pool_files, "minutes": None, "usd": 0.0,
                "basis": "the slot stage (five A8 agents over the files, then A2's public lookups) is not measured: no "
                         "calibration run is recorded, so nothing is counted for it"}
    a, lk, n = cal["slot_agents"], cal["public_lookups"], int(cal["files"])
    scale = pool_files / n
    calls, tokens_in, tokens_out = a["calls"] * scale, a["input_tokens"] * scale, a["output_tokens"] * scale
    agent_s = a["seconds"] * scale
    per_lookup = lk["seconds"] / lk["count"] if lk["count"] else 0.0
    lookups = int(lk["count"])
    lookup_s = min(lookups * per_lookup, CHECK_LIMIT_S)
    usd = _paid_usd(models.get("A8", ("", "")), paid, tokens_in, tokens_out) \
        + _paid_usd(models.get("A2", ("", "")), paid, lk["input_tokens"], lk["output_tokens"])
    return {"calibrated": True, "files": pool_files, "calls": round(calls), "input_tokens": round(tokens_in),
            "output_tokens": round(tokens_out), "agent_minutes": round(agent_s / 60, 1), "lookups": lookups,
            "lookup_minutes": round(lookup_s / 60, 1), "minutes": round((agent_s + lookup_s) / 60, 1), "usd": round(usd, 2),
            "calibration": {"date": cal["date"], "model": cal["model"], "delivery": cal["delivery"], "files": n},
            "basis": (f"measured on one calibration run, {cal['date']}, {cal['model']}, {cal['delivery']} ({n} files): the "
                      f"five slot agents took {a['calls']} model calls, {a['input_tokens']:,} input and "
                      f"{a['output_tokens']:,} output tokens in {a['seconds'] / 60:.1f} min, scaled by files "
                      f"({pool_files} here); {lk['count']} public lookups took {lk['seconds'] / 60:.1f} min "
                      f"({lk['calls']} calls), counted as {lookups} lookups, none longer than {LOOKUP_LIMIT_S} s and all together "
                      f"at most {CHECK_LIMIT_S // 60} min: a check not finished then is shown as pending by name; assumed: "
                      "time and tokens grow with the number of files, a slower or dearer model than the calibration's "
                      "changes them, and the tokens are priced as the agents' cache took them")}


def estimate(files: list[tuple[str, int]], models: Mapping[str, tuple[str, str]], paid: Collection[str],
             pool_files: int | None = None, calibration: dict[str, Any] | None = None) -> dict[str, Any]:
    """The run's estimate: `files` as `files_to_do` gives them, `models` each agent's (provider, model id) it starts on,
    `paid` the providers that cost money, `pool_files` the files the slot agents will read (the files already read and
    used, and these; default: `files`). Dollars only for the agents on a paid model."""
    per_file = [min(chars / CHARS_PER_TOKEN, READ_CAP_TOKENS) for _path, chars in files]
    calls = tuple(round(c * len(files)) for c in CALLS_PER_FILE)
    inputs = tuple(round(sum(c * (PROMPT_TOKENS + t / 2) for t in per_file)) for c in CALLS_PER_FILE)
    outputs = tuple(o * len(files) for o in OUTPUT_PER_FILE)
    usd = [0.0, 0.0]
    agents = []
    for agent, (share_in, share_out) in SHARES.items():
        provider, model = models.get(agent, ("", ""))
        costs = provider in paid
        agents.append({"agent": agent, "provider": provider, "model": model, "paid": costs})
        if not costs:
            continue
        p_in, p_write, p_read, p_out = PRICES[price_key(model) or DEAREST]
        uncached, read, written = CACHE_SHARE
        p_sent = uncached * p_in + read * p_read + written * p_write          # a token sent, as the cache took it
        for i in (0, 1):
            usd[i] += (share_in * inputs[i] * p_sent + share_out * outputs[i] * p_out) / 1e6
    slots = slot_stage(len(files) if pool_files is None else pool_files, models, paid, calibration)
    low, high = (round(u + slots["usd"], 2) for u in usd)
    return {"paid": any(a["paid"] for a in agents), "files": len(files), "characters": sum(c for _p, c in files),
            "calls_low": calls[0], "calls_high": calls[1], "input_tokens_low": inputs[0], "input_tokens_high": inputs[1],
            "output_tokens_low": outputs[0], "output_tokens_high": outputs[1], "usd_low": low, "usd_high": high,
            "usd": round((low + high) / 2, 2), "agents": agents, "slots": slots,
            "basis": ("tokens ≈ characters / 4 of each file's text; per file 6 to 10 model calls, each sending the "
                      "instructions (about 4,300 tokens) and half the file's text read so far, and 2,600 to 6,000 "
                      "output tokens, thinking included (measured on Claude's calibration run of 2026-11-29); the input "
                      "priced as Claude's prompt cache took it there (about 74 % read from the cache); each agent's "
                      "measured share (extraction about 63 % of the input) at its model's list price. The slot stage "
                      "(five A8 conversations over the files used, then A2's public lookups, T53) is counted apart, "
                      f"added to the dollars: {slots['basis']}")}
