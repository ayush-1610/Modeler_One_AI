"""An audit append the Part 11 database does not answer in time (plan 2026-11-28-one-journey P23, ST-04, OJ17 (a)).

No database here. The decisions are shown with the store's two steps replaced: the append's transaction (`_mirror`)
and the head read (`_head`). A listener that accepts connections and never answers stands for a database that does
not answer. The same paths against a real PostgreSQL 16 are in services/api/tests/test_part11_postgres.py.
- when the caller's wait ends, the call is cancelled, not left running;
- an append whose COMMIT may have landed is settled by one head read: it goes on only when the database holds exactly
  this record, fails when it does not, and fails with the runbook's error when the head read gets no answer;
- an append whose COMMIT the database answered goes on, whatever fails after it, and is not read again; one whose
  answer the store handled just after the caller looked goes on though its head read gets no answer, and so does one
  whose answer comes just before or as the caller's cancel is handled (the append's own `_mirror`, on a stand-in
  connection); a COMMIT that fails once the caller stopped waiting for it is logged with its own error;
- a refusal stays the refusal when the caller's wait ends while the transaction is being ended, before or after the
  caller looked, and leaves no error for asyncio to report; a ROLLBACK that gets no answer is ended by its bound and
  its connection closed; a head read that finds the database's last event is not the file chain's says "does not link";
- an append that ended before its COMMIT is not read again; a refused connection is logged with the runbook;
- a database that does not answer fails with the runbook's error, within the bounds;
- every error begins as a row of the runbook's table begins, and names the runbook;
- the database's own bounds must be shorter than the caller's wait.
"""

from __future__ import annotations

import asyncio
import gc
import logging
import re
import socket
import threading
import time
import uuid
from pathlib import Path

import pytest

from modeler_storage.audit import GENESIS_HASH
from modeler_storage.part11 import RUNBOOK, Part11Error, Part11Store, Part11Unanswered, _Loop

pytestmark = pytest.mark.req("T-05", "T-06")

ROOT = Path(__file__).resolve().parents[3]
NOWHERE = "postgresql+asyncpg://modeler@127.0.0.1:9/modeler"  # never reached: both steps are replaced
SHORT = dict(timeout=0.5, statement_timeout=0.2, lock_timeout=0.2, connect_timeout=0.2, head_read_timeout=0.5)
_ROWS = [re.compile(".*".join(re.sub(r"\bN\b", r"\\d+", re.escape(part)) for part in row.split("…")))
         for row in re.findall(r'^\| "([^"]+)"', (ROOT / RUNBOOK).read_text(encoding="utf-8"), re.MULTILINE)]
"""How each error in the runbook's table (its §2) begins, as a pattern: "…" is any text, N a number."""


def _as_the_runbook_says(exc: BaseException) -> None:
    """The error begins as a row of the runbook's table begins, and names the runbook, so QA finds what to do."""
    assert len(_ROWS) == 5 and RUNBOOK in str(exc) and any(row.match(str(exc)) for row in _ROWS), str(exc)


def _record(seq: int = 2, prev: str = "a" * 64, row_hash: str = "b" * 64) -> dict:
    return {"event": {"tenant_id": "acme", "seq": seq, "occurred_at": "2026-11-29T10:00:00+00:00", "actor": "u1",
                      "action": "test.event", "resource_type": "project", "resource_id": "p-1", "before": None,
                      "after": None, "reason": None, "request_id": None},
            "prev_hash": prev, "row_hash": row_hash}


def _steps(store: Part11Store, monkeypatch, *, attempt, head) -> dict:
    """The append's transaction replaced by `attempt(state)` (left as it is when None), the head read by `head()`;
    the head reads counted."""
    calls = {"head": 0}

    async def mirror(tenant, record, earlier, state):
        await attempt(state)

    async def read(tenant):
        calls["head"] += 1
        return await head()

    if attempt is not None:
        monkeypatch.setattr(store, "_mirror", mirror)
    monkeypatch.setattr(store, "_head", read)
    return calls


class _Connection:
    """A stand-in for the append's connection to a database whose last event of the company is `head`: each statement
    is answered at once, but the COMMIT, whose answer `commit(answer)` gives, and the ROLLBACK, which `rollback()`
    answers when given; `fetchrow` first runs `before_head()` when given, and answers after `head_delay` seconds. What
    was sent is in `sent`."""

    def __init__(self, head, *, commit=None, rollback=None, before_head=None, head_delay=0.0):
        self.head, self.commit, self.rollback, self.before_head, self.sent = head, commit, rollback, before_head, []
        self.head_delay = head_delay

    async def execute(self, query, *args):
        self.sent.append(query.split()[0])
        if query == "COMMIT":
            answer = asyncio.get_running_loop().create_future()
            self.commit(answer)
            return await answer  # as asyncpg's protocol awaits its waiter
        if query == "ROLLBACK" and self.rollback is not None:
            await self.rollback()
        return "OK"

    async def fetchval(self, query, *args):
        return uuid.UUID(int=1)

    async def fetchrow(self, query, *args):
        if self.before_head is not None:
            self.before_head()
        if self.head_delay:  # else answered at once, as asyncpg hands over an answer already read
            await asyncio.sleep(self.head_delay)
        return {"seq": self.head[0], "row_hash": self.head[1]}

    def terminate(self):
        self.sent.append("terminate")


class _Pool:
    """A stand-in for asyncpg's pool: hands out `conn`; its reset of a connection handed back takes `release()`."""

    def __init__(self, conn, release=None):
        self.conn, self._release = conn, release

    async def acquire(self, timeout=None):
        return self.conn

    async def release(self, conn):
        if self._release is not None:
            await self._release()


def _asked(store: Part11Store, monkeypatch) -> threading.Event:
    """Set once the caller has queued its cancel, looked whether the database answered, and asks the head read."""
    asked, real_head = threading.Event(), store.audit_head

    def audit_head(tenant):
        asked.set()
        return real_head(tenant)

    monkeypatch.setattr(store, "audit_head", audit_head)
    return asked


async def _never(state=None):
    await asyncio.sleep(60)


def test_a_call_the_caller_stopped_waiting_for_is_cancelled_not_left_running():
    loop, cancelled = _Loop(), threading.Event()

    async def slow():
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    with pytest.raises(TimeoutError):
        loop.run(slow(), 0.2)
    assert cancelled.wait(2)  # before P23 it kept running, and a COMMIT it reached later landed with nobody waiting

    async def own():
        raise TimeoutError("the coroutine's own")

    with pytest.raises(TimeoutError, match="the coroutine's own"):  # its own error, not taken for the wait ending
        loop.run(own(), 5)


def test_an_append_given_up_on_goes_on_only_when_the_database_holds_exactly_this_record(monkeypatch):
    record, third = _record(), _record(seq=3, prev="e" * 64, row_hash="f" * 64)
    linked, unlinked = _record(prev="a" * 64, row_hash="e" * 64), _record(prev="d" * 64, row_hash="e" * 64)
    for appended, earlier, head, refused in [
            (record, [], (2, record["row_hash"]), None),            # the late COMMIT landed: the file line is written
            (record, [], (1, record["prev_hash"]), "did not take"),  # it did not: nothing is written anywhere
            (record, [], (2, "c" * 64), "already holds"),            # another event 2: the company stops
            (record, [], (1, "c" * 64), "acme audit event 2 does not link"),  # its event 1 is not the file chain's:
            # before, "did not take", which QA reads as both chains agreeing
            (third, [linked], (1, "a" * 64), "did not take"),        # the database lacks event 2 too (a backfill)
            (third, [unlinked], (1, "a" * 64), "acme audit event 2 does not link")]:  # and the file chain's 2 is not
        store = _store()                                                           # the one after its 1

        async def answer(head=head):
            return head

        calls = _steps(store, monkeypatch, attempt=_never, head=answer)
        if refused is None:
            store.mirror_audit("acme", appended, lambda first, earlier=earlier: earlier)
        else:
            with pytest.raises(Part11Error, match=refused) as raised:
                store.mirror_audit("acme", appended, lambda first, earlier=earlier: earlier)
            assert not isinstance(raised.value, Part11Unanswered)
            _as_the_runbook_says(raised.value)
        assert calls["head"] == 1


def test_an_append_whose_head_read_gets_no_answer_fails_with_the_runbooks_error_and_is_logged(monkeypatch, caplog):
    record = _record()
    store = _store()
    calls = _steps(store, monkeypatch, attempt=_never, head=_never)
    started = time.monotonic()
    with caplog.at_level(logging.ERROR, logger="modeler_storage.part11"), \
            pytest.raises(Part11Unanswered, match=re.escape(RUNBOOK)) as raised:
        store.mirror_audit("acme", record, lambda first: [])
    assert time.monotonic() - started < SHORT["timeout"] + SHORT["head_read_timeout"] + 0.5  # bounded, not 30 s
    assert calls["head"] == 1 and "did not answer whether it holds acme audit event 2" in str(raised.value)
    _as_the_runbook_says(raised.value)
    # QA matches the database's row against the attempted record: its number, action and row_hash are in the log
    assert "acme audit event 2" in caplog.text and "test.event" in caplog.text and record["row_hash"] in caplog.text
    assert (ROOT / RUNBOOK).is_file()


def test_only_an_append_whose_commit_may_have_landed_is_read_again(monkeypatch, caplog):
    record = _record()

    async def answer():
        return (1, record["prev_hash"])

    async def refused(state):  # the connection refused: nothing was sent
        raise ConnectionRefusedError("refused")

    async def slow_connect(state):  # no connection within connect_timeout: nothing was sent
        raise TimeoutError()

    async def refused_statement(state):  # a statement refused before the COMMIT: the transaction rolled back
        raise RuntimeError("value too long for type character(64)")

    async def lost_in_commit(state):  # the COMMIT was sent, then the connection was lost: it may have landed
        state["commit_sent"] = True
        raise ConnectionResetError("lost during COMMIT")

    store = _store()
    calls = _steps(store, monkeypatch, attempt=refused, head=answer)
    with caplog.at_level(logging.ERROR, logger="modeler_storage.part11"), pytest.raises(ConnectionRefusedError):
        store.mirror_audit("acme", record, lambda first: [])  # raised as it came, as before P23 (callers catch OSError)
    assert "no connection to the Part 11 database for acme audit event 2 (ConnectionRefusedError: refused)" in caplog.text
    assert RUNBOOK in caplog.text  # the log line names what the system's own error does not
    for attempt, cls, said in [(slow_connect, Part11Unanswered, "did not answer in time .* was not written, to the database"),
                               (refused_statement, Part11Error, "did not take acme audit event 2 .RuntimeError: value too long")]:
        calls = _steps(store, monkeypatch, attempt=attempt, head=answer)
        with pytest.raises(cls, match=said) as raised:
            store.mirror_audit("acme", record, lambda first: [])
        _as_the_runbook_says(raised.value)
        assert calls["head"] == 0
    calls = _steps(store, monkeypatch, attempt=lost_in_commit, head=answer)
    with pytest.raises(Part11Error, match="did not take acme audit event 2 .*ConnectionResetError") as raised:
        store.mirror_audit("acme", record, lambda first: [])
    _as_the_runbook_says(raised.value)
    assert calls["head"] == 1


@pytest.mark.parametrize("fails", ["a refused connection", "a statement refused", "another event at its seq",
                                   "no answer"])
def test_every_failed_append_is_logged_with_its_action_so_qa_can_check_its_change(monkeypatch, caplog, fails):
    record = _record()

    async def refused(state):
        raise ConnectionRefusedError("refused")

    async def refused_statement(state):
        raise RuntimeError("value too long for type character(64)")

    async def another():
        return (2, "c" * 64)

    attempt, head = {"a refused connection": (refused, another), "a statement refused": (refused_statement, another),
                     "another event at its seq": (_never, another), "no answer": (_never, _never)}[fails]
    store = _store()
    _steps(store, monkeypatch, attempt=attempt, head=head)
    with caplog.at_level(logging.ERROR, logger="modeler_storage.part11"), pytest.raises((Part11Error, OSError)):
        store.mirror_audit("acme", record, lambda first: [])
    # the error names only the company and the event; QA needs the action to check its change (the runbook's §3.3)
    assert ("acme audit event 2 was not written to the file chain (action test.event on project p-1 by u1 at "
            f"2026-11-29T10:00:00+00:00, row_hash {record['row_hash']})") in caplog.text
    assert RUNBOOK in caplog.text


def test_an_append_whose_commit_the_database_answered_goes_on_whatever_fails_after_it(monkeypatch, caplog):
    record = _record()

    async def answer():  # a head read would answer that the database does not hold it: it must not be asked
        return (1, record["prev_hash"])

    def answered(then):
        async def attempt(state):  # the COMMIT answered COMMIT, then the pool's reset of the connection fails or stalls
            state["commit_sent"] = state["committed"] = True
            await then()
        return attempt

    async def lost():
        raise ConnectionResetError("lost while the pool reset the connection")

    async def release_bound():
        raise TimeoutError()

    for then, said in [(lost, "ConnectionResetError"), (release_bound, "TimeoutError"),
                       (_never, "no answer within 0.5 s")]:  # the last: the caller's wait ends while the reset runs
        store = _store()
        calls = _steps(store, monkeypatch, attempt=answered(then), head=answer)
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
            store.mirror_audit("acme", record, lambda first: [])  # before: the head read, and "did not take"
        assert calls["head"] == 0, said
        assert f"acme audit event 2: the database answered its COMMIT, then {said}" in caplog.text


def test_a_commit_the_store_learns_was_answered_after_the_caller_looked_goes_on_though_the_head_read_gets_no_answer(
        monkeypatch, caplog):
    record = _record()
    store = _store()
    asked, real_head = threading.Event(), store.audit_head

    def audit_head(tenant):  # the caller has looked whether the COMMIT was answered (not yet) and asks the head read
        asked.set()
        return real_head(tenant)

    async def answered_as_the_wait_ends(state):
        state["commit_sent"] = True
        asked.wait(5)  # the store's thread, handling the COMMIT's answer, is held up (the GIL, the CPU) past that look
        state["committed"] = True  # the database answered COMMIT
        await _never()  # the pool's reset of the connection, which the queued cancel then ends

    monkeypatch.setattr(store, "audit_head", audit_head)
    calls = _steps(store, monkeypatch, attempt=answered_as_the_wait_ends, head=_never)
    with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
        store.mirror_audit("acme", record, lambda first: [])  # before: Part11Unanswered, no file line, and the
        # database holding the event, so every later append of the company stops with "already holds"
    assert asked.is_set() and calls["head"] == 1
    assert "acme audit event 2: the database answered its COMMIT, then no answer within 0.5 s" in caplog.text


@pytest.mark.parametrize("comes", ["before the store reads it", "as the store reads it"])
def test_a_commit_answered_as_the_callers_cancel_comes_is_recorded_though_the_head_read_gets_no_answer(
        monkeypatch, caplog, comes):
    record, store = _record(), _store()
    asked = _asked(store, monkeypatch)

    def answered(answer):  # the database has committed, and the store's thread is held up (the GIL, the CPU) until
        loop = answer.get_loop()  # the caller has queued its cancel and asks the head read

        def held_up():
            asked.wait(5)
            if comes == "as the store reads it":  # asyncpg's reader hands the answer to its waiter; the task's wakeup
                answer.set_result("COMMIT")       # comes after the cancel (awaited directly: CancelledError instead)
            else:  # the reader runs after the cancel (awaited directly: the waiter is cancelled, the answer dropped)
                loop.call_soon(lambda: answer.cancelled() or answer.set_result("COMMIT"))

        loop.call_soon(held_up)

    conn = _Connection((1, record["prev_hash"]), commit=answered)
    store._pool = _Pool(conn)
    calls = _steps(store, monkeypatch, attempt=None, head=_never)  # another session holds the company's lock
    with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
        store.mirror_audit("acme", record, lambda first: [])  # before: Part11Unanswered and no file line, while the
        # database holds the event, so every later append of the company stops with "already holds"
    assert asked.is_set() and calls["head"] == 1
    assert conn.sent[-1] == "COMMIT"  # nothing sent after it: no ROLLBACK on a transaction the COMMIT ended
    assert "acme audit event 2: the database answered its COMMIT, then no answer within 0.5 s" in caplog.text


def test_a_commit_that_fails_once_the_caller_stopped_waiting_is_logged_with_its_error(monkeypatch, caplog):
    record, store = _record(), _store()
    asked = _asked(store, monkeypatch)

    def fails_once_the_caller_gave_up(answer):  # the COMMIT in flight as the caller's wait ends: its error comes
        loop = answer.get_loop()  # while the store still waits for it, once the caller has queued its cancel

        def held_up():
            asked.wait(5)
            loop.call_soon(answer.set_exception, ConnectionResetError("the server closed the connection during COMMIT"))

        loop.call_soon(held_up)

    async def behind():  # the head read: the database does not hold the event
        await asyncio.sleep(0.1)
        return (1, record["prev_hash"])

    store._pool = _Pool(_Connection((1, record["prev_hash"]), commit=fails_once_the_caller_gave_up))
    _steps(store, monkeypatch, attempt=None, head=behind)
    with (caplog.at_level(logging.WARNING, logger="modeler_storage.part11"),
          pytest.raises(Part11Error, match=r"did not take acme audit event 2 \(no answer within 0.5 s\)")):
        store.mirror_audit("acme", record, lambda first: [])
    assert asked.is_set()
    assert ("acme audit event 2: its COMMIT failed (ConnectionResetError: the server closed the connection during "
            "COMMIT)") in caplog.text  # before: in no line, which all said "no answer within 0.5 s"


@pytest.mark.parametrize("refusal, when", [("already holds", "before the caller looks"),
                                           ("does not link", "before the caller looks"),
                                           ("does not link", "after the caller looked")])
def test_a_refusal_stays_the_refusal_when_the_callers_wait_ends_while_the_transaction_is_ended(monkeypatch, refusal,
                                                                                                when):
    record, store = _record(), _store()
    asked = _asked(store, monkeypatch)
    head = (2, "c" * 64) if refusal == "already holds" else (1, "c" * 64)
    held_up = (lambda: asked.wait(5)) if when == "after the caller looked" else None  # the store's thread, past the
    # caller's look, refuses at once after it; else the refusal comes before the caller's wait ends
    conn = _Connection(head, rollback=_never, before_head=held_up)  # the ROLLBACK not answered: `_end` closes the
    store._pool = _Pool(conn, release=_never)  # connection after its bound; and the pool's reset outlasts the wait
    calls = _steps(store, monkeypatch, attempt=None, head=_never)  # a head read gets no answer
    with pytest.raises(Part11Error, match=f"acme audit event 2 {refusal}|already holds acme audit event 2") as raised:
        store.mirror_audit("acme", record, lambda first: [])  # before: Part11Unanswered "did not answer whether it
        # holds", which QA reads as not known, while the database had refused
    assert not isinstance(raised.value, Part11Unanswered) and refusal in str(raised.value)
    assert calls["head"] == (1 if when == "after the caller looked" else 0)
    _as_the_runbook_says(raised.value)


def test_a_rollback_that_gets_no_answer_is_ended_by_its_bound_and_its_connection_closed():
    record, store = _record(), Part11Store(NOWHERE, **(SHORT | {"timeout": 2.0}))
    conn = _Connection((2, "c" * 64), rollback=_never)  # refused ("already holds"); its ROLLBACK never answered
    store._pool = _Pool(conn)
    started = time.monotonic()
    with pytest.raises(Part11Error, match="already holds acme audit event 2"):
        store.mirror_audit("acme", record, lambda first: [])
    assert time.monotonic() - started < 1.0  # `_end`'s bound (0.2 s), not the caller's wait (2 s)
    assert conn.sent[-2:] == ["ROLLBACK", "terminate"]  # closed: without the bound, a ROLLBACK nothing ends holds its
    # connection, and four such appends leave the pool with none free for any company


def test_a_refusal_whose_rollback_the_callers_wait_ends_on_leaves_no_error_for_asyncio_to_report(caplog):
    record, store = _record(), Part11Store(NOWHERE, **(SHORT | {"connect_timeout": 0.4}))  # `_end`'s bound past the wait

    async def slow_rollback():
        await asyncio.sleep(0.3)

    conn = _Connection((2, "c" * 64), head_delay=0.3, rollback=slow_rollback)  # refused at 0.3 s ("already holds"),
    store._pool = _Pool(conn)  # its ROLLBACK answered at 0.6 s, after the caller's 0.5 s wait has ended
    with caplog.at_level(logging.WARNING):
        with pytest.raises(Part11Error, match="already holds acme audit event 2") as raised:
            store.mirror_audit("acme", record, lambda first: [])
        assert not isinstance(raised.value, Part11Unanswered)
        del raised  # its traceback holds the append's task, through the caller's future
        time.sleep(0.3)  # the append's task has ended on the store's loop
        gc.collect()  # and is collected: asyncio reports an error of it that nobody retrieved
    assert "Task exception was never retrieved" not in caplog.text  # before: asyncio's ERROR, with the refusal
    assert conn.sent[-2:] == ["ROLLBACK", "terminate"]


def test_a_database_that_does_not_answer_fails_with_the_runbooks_error_within_its_bounds():
    with socket.socket() as hole:
        hole.bind(("127.0.0.1", 0))
        hole.listen(16)  # the kernel accepts the connection; nothing ever answers
        store = Part11Store(f"postgresql+asyncpg://modeler@127.0.0.1:{hole.getsockname()[1]}/modeler",
                            **(SHORT | {"timeout": 2.0, "head_read_timeout": 1.0}))
        started = time.monotonic()
        with pytest.raises(Part11Unanswered, match=re.escape(RUNBOOK)) as raised:
            store.mirror_audit("hole-co", _record(seq=1, prev=GENESIS_HASH), lambda first: [])
    assert time.monotonic() - started < 2.0  # the connect bound, not the caller's wait
    assert "hole-co audit event 1 was not written" in str(raised.value)
    _as_the_runbook_says(raised.value)


def test_the_databases_own_bounds_must_be_shorter_than_the_callers_wait():
    for bad in [dict(statement_timeout=30), dict(lock_timeout=31), dict(connect_timeout=10), dict(statement_timeout=0)]:
        with pytest.raises(ValueError, match="shorter than the caller's wait"):
            Part11Store(NOWHERE, **bad)
    Part11Store(NOWHERE)  # the defaults: 5 s on the server, 30 s for the caller, 10 s for the head read


def _store() -> Part11Store:
    return Part11Store(NOWHERE, **SHORT)
