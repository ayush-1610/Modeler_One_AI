"""What the room's slot stage takes (T59), read from a recorded calibration run, never guessed.

`slot_calibration.json` (beside this file) is written by a calibration run on a real model (`Recorder` wraps the model
each part of the stage asks and counts its calls, tokens and seconds; the live test `test_t59_calibration_live` drives the
delivery and calls `measure`): per file read, the five slot agents' calls, tokens and seconds; per public lookup, A2's
calls, tokens and seconds. It is stored with its date, model, delivery and run, and `dataroom.cost.estimate` says them in
its basis. With no file, the estimate says the stage is not measured and counts nothing for it.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

PATH = Path(__file__).with_name("slot_calibration.json")


def load(path: Path | None = None) -> dict[str, Any] | None:
    """The recorded calibration, or None (no run recorded yet, or its file unreadable: nothing is guessed in its place)."""
    try:
        data = json.loads((path or PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    need = {"date", "model", "delivery", "files", "slot_agents", "public_lookups"}
    return data if isinstance(data, dict) and need <= data.keys() and data["files"] else None


class Recorder:
    """A model that passes every call to `inner` and counts them: calls, tokens as the provider reported them, seconds."""

    def __init__(self, inner: Any, into: Recorder | None = None):
        self.inner, self.into = inner, into          # `into`: a total these calls are added to as well (one per stage part)
        self.calls = self.input_tokens = self.output_tokens = 0
        self.seconds = 0.0

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        started = time.monotonic()
        before = (self.input_tokens, self.output_tokens)
        try:
            result = self.inner.complete(messages, tools)
        finally:
            self.seconds += time.monotonic() - started
        usage = getattr(result, "usage", None) or {}
        self.calls += 1
        self.input_tokens += (int(usage.get("input_tokens") or 0) + int(usage.get("cache_creation_input_tokens") or 0)
                              + int(usage.get("cache_read_input_tokens") or 0))
        self.output_tokens += int(usage.get("output_tokens") or 0)
        if self.into is not None:
            self.into.calls += 1
            self.into.input_tokens += self.input_tokens - before[0]
            self.into.output_tokens += self.output_tokens - before[1]
            self.into.seconds += time.monotonic() - started
        return result

    def totals(self) -> dict[str, float]:
        return {"calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "seconds": round(self.seconds, 1)}


def measure(*, date: str, model: str, delivery: str, files: int, characters: int, agents: Recorder, lookups: Recorder,
            lookup_count: int, pending: list[str], note: str = "") -> dict[str, Any]:
    """The calibration record of one run: the five slot agents' totals over `files`, A2's over `lookup_count` lookups
    (those that did not finish in time are named in `pending`)."""
    return {"date": date, "model": model, "delivery": delivery, "files": files, "characters": characters, "note": note,
            "slot_agents": agents.totals(), "public_lookups": {"count": lookup_count, "pending": pending, **lookups.totals()}}


def write(record: dict[str, Any], path: Path | None = None) -> Path:
    target = path or PATH
    target.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target
