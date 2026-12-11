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

**A first reading** (T79: A8's model reads each file into its frozen reading, `checklist_reader.read_file`) is not one
conversation but several: one per group of its checklist's items, one second reading of the required items, one open
pass; a file code cannot type is typed first, then has the open pass. Not measured yet (no real reading has run, T89 and
T90 record them): each of those conversations is counted as one A8 extraction of the calibration above, which bounds a
conversation over one file from above (`reader_conversations`; the basis says so). A file with a frozen reading costs
nothing: the one this project uses, or the tenant's reading of the same bytes by this reader (another project's), is
used with no model call. Every file is read whatever its triage says (the triage only chooses what the project uses).

The input is priced as Claude's prompt cache took it (`usage_report.CACHE_SHARE`: about 74 % read at a tenth of the
price, 26 % written at 1.25 times it); only Claude is paid here (`PAID_PROVIDERS`). A file not read yet counts its bytes
as its characters (an overestimate for a PDF or a workbook, bounded by the cap). A file already extracted, or with a
frozen reading, is not read again (a re-run, a resumed run, another project of the tenant) and costs nothing.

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
from typing import Any, get_args

from modeler_agents.dataroom import slot_calibration
from modeler_agents.slots.verify import CHECK_LIMIT_S, LOOKUP_LIMIT_S
from modeler_agents.usage_report import CACHE_SHARE, DEAREST, DELIVERY_TOKENS, PRICES, price_key
from modeler_project.dataroom.doc_types import DocType, doc_types
from modeler_project.dataroom.file_readings import ReadingStore
from modeler_project.dataroom.reading_checklists import ChecklistItem, ChecklistSet, checklists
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


def _frozen(readings: ReadingStore, store: DataRoomStore, sha: str, doc: Any, ocr: bool) -> bool:
    """Whether the run will use a frozen reading of these bytes with no model call (`frozen.reading_for`'s order): the one
    this project accepted, else the tenant's by this reader. A file not read yet (`doc` None) has no parse to key it by:
    a reading of the same bytes by this reader's checklists, prompt and line reader, with a parse of this code's version
    (`SOURCE_VERSION`), stands for it."""
    from modeler_agents.dataroom.checklist_reader import READ_PROMPT_VERSION, reading_version
    from modeler_intake.room import LINES_VERSION
    from modeler_intake.source import SOURCE_VERSION

    if readings.used(sha, store.ws.project_id) is not None:
        return True
    sets = checklists()
    if doc is not None:
        return readings.current(sha, reading_version(doc, checklists=sets, ocr=ocr)) is not None
    return any(r.kind != "imported" and r.reader.checklist_version == sets.version
               and r.reader.prompt_version == READ_PROMPT_VERSION and r.reader.lines_version == LINES_VERSION
               and f" {SOURCE_VERSION}+" in r.reader.parser for r in readings.readings(sha))


def _gained(readings: ReadingStore, store: DataRoomStore, f: Any, doc: Any) -> tuple[ChecklistItem, ...]:
    """The checklist items the run will read for a file the project uses whose reading predates them (`frozen.add_items`,
    T80); none for a file read in whole or not at all."""
    from modeler_agents.dataroom.frozen import items_to_add

    if doc is None or (f.triage is not None and f.triage.purpose != "used"):
        return ()
    todo = items_to_add(readings, f.sha256, store.ws.project_id, doc, ocr=bool(f.ocr_pages), sets=checklists())
    return todo[1] if todo else ()


def files_to_do(store: DataRoomStore) -> list[tuple[str, int]]:
    """Each file the agents still have to read, with its text's characters (a file not read yet: its bytes): every file
    with no extraction in this project and no frozen reading to use (T79), whatever its triage says; and every file
    whose reading the run adds new checklist items to (T80)."""
    from modeler_intake.room import document_text, expand_uploads

    readings = ReadingStore(store.ws)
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
            if not _frozen(readings, store, sha, None, False):
                out.append((path, len(data)))
            continue
        if f.duplicate_of or f.same_content_as or f.state not in ("read", "partly_read"):
            continue
        doc = store.doc(sha)
        if not _gained(readings, store, f, doc) and (store.extraction(sha) is not None
                                                     or _frozen(readings, store, sha, doc, bool(f.ocr_pages))):
            continue
        chars = sum(len(line) for _part, lines in document_text(doc) for line in lines) if doc is not None else len(data)
        out.append((f.path, chars))
    return out


_TYPES: tuple[DocType, ...] = get_args(DocType)


def _conversations(items: tuple[ChecklistItem, ...]) -> int:
    """A first reading's conversations over a file with these checklist items: one per group, one second reading when
    an item is required, one open pass (`checklist_reader.read_file`)."""
    return len({i.group for i in items}) + any(i.required for i in items) + 1


def reader_conversations(store: DataRoomStore, files: list[tuple[str, int]],
                         sets: ChecklistSet | None = None) -> dict[str, tuple[int, int]]:
    """The conversations a first reading of each file in `files` (as `files_to_do` gives them) takes, low and high
    (plan T79, not measured): a file read by the read stage by its types (`doc_types`), the same each way; one code
    cannot type is typed first, then its open pass, and at most the largest checklist's (the model may give it a type);
    a file not read yet, 2 to the largest checklist's."""
    sets = sets or checklists()
    largest = max(_conversations(sets.for_types((t,))) for t in _TYPES if t != "other")
    readings = ReadingStore(store.ws)
    records = {f.path: f for f in store.files()}
    docs = {path: store.doc(f.sha256) for path, f in records.items()}
    out: dict[str, tuple[int, int]] = {}
    for path, _chars in files:
        doc = docs.get(path)
        if path in records and (gained := _gained(readings, store, records[path], doc)):
            n = len({i.group for i in gained}) + any(i.required for i in gained)      # no open pass
            out[path] = (n, n)
            continue
        if doc is None:
            out[path] = (2, largest + 1)
            continue
        types = doc_types(doc, name=doc.name).types
        out[path] = (2, largest + 1) if types == ("other",) else (_conversations(sets.for_types(types)),) * 2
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
             pool_files: int | None = None, calibration: dict[str, Any] | None = None,
             reading: Mapping[str, tuple[int, int]] | None = None) -> dict[str, Any]:
    """The run's estimate: `files` as `files_to_do` gives them, `models` each agent's (provider, model id) it starts on,
    `paid` the providers that cost money, `pool_files` the files the slot agents will read (the files already read and
    used, and these; default: `files`). Dollars only for the agents on a paid model. `reading`: the conversations of
    each file's first reading, low and high (`reader_conversations`); A8's share of a file is counted once per
    conversation. Without it, one A8 extraction a file, as measured."""
    per_file = [min(chars / CHARS_PER_TOKEN, READ_CAP_TOKENS) for _path, chars in files]
    # the conversations of each file's reading, low and high: one extraction's worth of A8's work each
    conv = [(reading or {}).get(path, (1, 1)) for path, _chars in files]
    one_in = tuple(round(sum(c * (PROMPT_TOKENS + t / 2) for t in per_file)) for c in CALLS_PER_FILE)     # one each
    one_out = tuple(o * len(files) for o in OUTPUT_PER_FILE)
    a8_in = tuple(round(sum(c * (PROMPT_TOKENS + t / 2) * n[i] for t, n in zip(per_file, conv, strict=True)))
                  for i, c in enumerate(CALLS_PER_FILE))
    a8_out = tuple(o * sum(n[i] for n in conv) for i, o in enumerate(OUTPUT_PER_FILE))
    share_in, share_out = SHARES.get("A8", (0.0, 0.0))
    # the second reading (one conversation of a file with required items: 3 conversations or more) runs on the
    # `reader_second` agent's model when one is set; else it is A8's model's, counted with A8 above
    has_second = "reader_second" in models and reading is not None
    second_in = tuple(round(sum(c * (PROMPT_TOKENS + t / 2) for t, n in zip(per_file, conv, strict=True) if n[i] >= 3))
                      if has_second else 0 for i, c in enumerate(CALLS_PER_FILE))
    second_out = tuple(o * sum(1 for n in conv if n[i] >= 3) if has_second else 0 for i, o in enumerate(OUTPUT_PER_FILE))
    # every agent's share of one extraction a file, and A8's share once more for each conversation past the first
    inputs = tuple(round(one_in[i] + share_in * (a8_in[i] - one_in[i])) for i in (0, 1))
    outputs = tuple(round(one_out[i] + share_out * (a8_out[i] - one_out[i])) for i in (0, 1))
    calls = tuple(round(c * len(files) + share_in * c * sum(n[i] - 1 for n in conv)) for i, c in enumerate(CALLS_PER_FILE))
    usd = [0.0, 0.0]
    agents = []
    for agent, (agent_in, agent_out) in SHARES.items():
        provider, model = models.get(agent, ("", ""))
        costs = provider in paid
        agents.append({"agent": agent, "provider": provider, "model": model, "paid": costs})
        if not costs:
            continue
        p_in, p_write, p_read, p_out = PRICES[price_key(model) or DEAREST]
        uncached, read, written = CACHE_SHARE
        p_sent = uncached * p_in + read * p_read + written * p_write          # a token sent, as the cache took it
        sent, got = (a8_in, a8_out) if agent == "A8" else (one_in, one_out)    # A8's model reads each conversation
        if agent == "A8":
            sent, got = tuple(a - b for a, b in zip(sent, second_in, strict=True)), \
                tuple(a - b for a, b in zip(got, second_out, strict=True))
        for i in (0, 1):
            usd[i] += (agent_in * sent[i] * p_sent + agent_out * got[i] * p_out) / 1e6
    if has_second:                          # A8's share of one extraction for each second reading, at its own model
        provider, model = models["reader_second"]
        costs = provider in paid
        agents.append({"agent": "reader_second", "provider": provider, "model": model, "paid": costs})
        if costs:
            p_in, p_write, p_read, p_out = PRICES[price_key(model) or DEAREST]
            uncached, read, written = CACHE_SHARE
            p_sent = uncached * p_in + read * p_read + written * p_write
            for i in (0, 1):
                usd[i] += (share_in * second_in[i] * p_sent + share_out * second_out[i] * p_out) / 1e6
    first = sum(n[0] for n in conv), sum(n[1] for n in conv)
    reader = None if reading is None else {
        "calibrated": False, "conversations_low": first[0], "conversations_high": first[1],
        "basis": (f"a first reading of each file: {first[0]} to {first[1]} conversations in all (one per group of its "
                  "checklist's items, one second reading of the required items, one open pass; a file code cannot type "
                  "is typed first), each counted as one A8 extraction of the calibration run: not measured yet (T89, "
                  "T90 record real readings), an upper bound for a conversation over one file. A file with a frozen "
                  "reading costs nothing")}
    slots = slot_stage(len(files) if pool_files is None else pool_files, models, paid, calibration)
    low, high = (round(u + slots["usd"], 2) for u in usd)
    return {"paid": any(a["paid"] for a in agents), "files": len(files), "characters": sum(c for _p, c in files),
            "calls_low": calls[0], "calls_high": calls[1], "input_tokens_low": inputs[0], "input_tokens_high": inputs[1],
            "output_tokens_low": outputs[0], "output_tokens_high": outputs[1], "usd_low": low, "usd_high": high,
            "usd": round((low + high) / 2, 2), "agents": agents, "slots": slots, "reader": reader,
            "basis": ((reader["basis"] + ". " if reader else "")
                      + "tokens ≈ characters / 4 of each file's text; per file 6 to 10 model calls, each sending the "
                      "instructions (about 4,300 tokens) and half the file's text read so far, and 2,600 to 6,000 "
                      "output tokens, thinking included (measured on Claude's calibration run of 2026-11-29); the input "
                      "priced as Claude's prompt cache took it there (about 74 % read from the cache); each agent's "
                      "measured share (extraction about 63 % of the input) at its model's list price. The slot stage "
                      "(five A8 conversations over the files used, then A2's public lookups, T53) is counted apart, "
                      f"added to the dollars: {slots['basis']}")}
