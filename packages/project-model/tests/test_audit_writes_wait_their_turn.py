"""Audit writes while the Part 11 database does not answer wait their turn (plan 2026-11-28-one-journey P23; its runbook,
docs/runbooks/part11-audit-mirror.md §3.1).

The file chain's lock is one for the whole API process and is held for the whole mirror call
(`modeler_project.audit.AuditLog.append`), so one company's write that gets no answer keeps every other company's
waiting: each fails only once the writes before it have, and an action can take well past one write's 40 s. A listener
that accepts connections and never answers stands for the database; its bounds are shortened.
"""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

import pytest

from modeler_project import FileProjectStore
from modeler_storage.part11 import RUNBOOK, Part11Store, Part11Unanswered

pytestmark = pytest.mark.req("T-05", "T-06")

ROOT = Path(__file__).resolve().parents[3]
CONNECT = 0.3
"""The connect bound: a write that gets no connection fails after it ("did not answer in time")."""


def test_audit_writes_wait_their_turn_behind_one_the_database_does_not_answer(tmp_path):
    with socket.socket() as hole:
        hole.bind(("127.0.0.1", 0))
        hole.listen(16)  # the kernel accepts the connection; nothing ever answers
        db = Part11Store(f"postgresql+asyncpg://modeler@127.0.0.1:{hole.getsockname()[1]}/modeler", timeout=2.0,
                         statement_timeout=0.3, lock_timeout=0.3, connect_timeout=CONNECT, head_read_timeout=1.0)
        store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
        took: dict[str, float] = {}
        start = threading.Barrier(3)

        def write(tenant: str) -> None:
            start.wait()
            started = time.monotonic()
            try:
                store.audit(tenant).append(actor="u1", action="test.event", resource_type="project", resource_id="p-1")
            except Part11Unanswered:
                took[tenant] = time.monotonic() - started

        writers = [threading.Thread(target=write, args=(tenant,)) for tenant in ("a-co", "b-co", "c-co")]
        for writer in writers:
            writer.start()
        for writer in writers:
            writer.join(10)
    assert sorted(took) == ["a-co", "b-co", "c-co"]  # each failed, with nothing written
    assert all((tmp_path / t / "audit.jsonl").read_text(encoding="utf-8") == "" for t in took)
    # each takes at least the connect bound; side by side all three would end at about one bound, in turn the last
    # ends after three
    assert max(took.values()) >= 2.5 * CONNECT
    checks = " ".join((ROOT / RUNBOOK).read_text(encoding="utf-8").split("## 3.", 1)[1].split("2. **", 1)[0].split())
    assert "one audit write fails within 40 s" in checks  # before: "within 40 s at most", for every action
    assert "writes that arrive meanwhile wait their turn behind it" in checks and "well past 40 s" in checks
    assert "the API answers no request at all, for any company" in checks  # the async routes that write on the loop
