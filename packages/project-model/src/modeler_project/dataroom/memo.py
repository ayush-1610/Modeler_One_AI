"""An exact memo of a pure computation the room's rebuild repeats (plan 2026-11-28, phase 3: never redo).

A rebuild of the room ran every study's NCA setting search and every dissolution profile's Weibull fit again on each
change, a decision or an agent's turn that changed none of their inputs (2026-11-29: NCA about 495 times per rebuild of
the made-up delivery's 16 profiles). A `Memo` keeps a computation's result by its whole input, compared field by
field (a hashable key built from every value it reads), and gives the same result while the input is the same. The
results kept are frozen. Bounded, newest kept. A memo of one process, not job state (C8): another process computes the
same values for itself."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any


class Memo:
    def __init__(self, size: int = 256) -> None:
        self.size = size
        self.kept: OrderedDict[Hashable, Any] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: Hashable, make: Callable[[], Any]) -> Any:
        """`make()`, computed once per `key` while it is kept."""
        with self._lock:
            if key in self.kept:
                self.kept.move_to_end(key)
                return self.kept[key]
        value = make()
        with self._lock:
            self.kept[key] = value
            while len(self.kept) > self.size:
                self.kept.popitem(last=False)
        return value


__all__ = ["Memo"]
