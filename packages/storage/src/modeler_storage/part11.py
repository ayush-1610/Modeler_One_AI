"""Part 11 records in PostgreSQL (production readiness P2; docs/plans/2026-10-15-part11-records-postgres.md).

A production deployment keeps a copy of every audit event and every signature in the database of
deploy/server/postgres.sh, where the API's login cannot change or remove a row (the `reject_mutation` triggers, and
no UPDATE/DELETE/TRUNCATE grant):

- `Part11Store.mirror_audit` is called by the file audit chain (`modeler_project.audit.AuditLog`) inside its lock,
  before a line is written: the record goes in with the file chain's own hashes, after any records the database is
  missing (the history from before the switch, a past outage), so the copy is complete and in order. A database that
  refuses, or that disagrees with the file chain, stops the append, and so the action.
- A database that does not answer in time (plan 2026-11-28-one-journey P23, ST-04): the append's transaction is
  bounded on the server, the call is cancelled when the caller's wait ends, and one head read under the company's
  lock then says whether the COMMIT landed. The COMMIT runs in a task the caller's cancel does not reach, so its
  answer is recorded whenever the store's thread reads it, and a COMMIT the database answered is final, whatever
  befalls the connection after it; a refusal is recorded too, and stays the refusal. The file line is written only
  when the database holds exactly this record; a database row is never copied into the file chain (OJ17 (a)). When
  the head read fails (no answer, or refused at once) and the COMMIT's answer has not been read by the end of the
  head read's time, the append fails with `Part11Unanswered`, which names the runbook for QA (`RUNBOOK`).
- `Part11Store.record_signature` writes a signature, with its signer upserted into `users` by token subject.
- `verify_all` (``python -m modeler_api.part11 verify``, nightly from postgres.sh) checks every tenant, with a file
  chain or in the database: each file record is in the database with the same hashes and event, the database chain
  recomputes, and the database holds no event the file chain lacks, read once the company's lock has been taken, so an
  audit write still in flight has ended. A file chain rewritten, shortened, with a line removed or missing after the
  fact no longer matches.

Records are plain dicts in the file chain's line shape (``{"event": {...}, "prev_hash", "row_hash"}``), so this
module needs nothing above it. Tenants are named in the chain (``"dev"``) and keyed by UUID in the schema; the name
maps through ``tenants.slug`` and the hashes cover the name, exactly as the file chain computed them.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import json
import logging
import threading
import time
import uuid
from collections.abc import Callable, Coroutine, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any, NoReturn

from modeler_storage.audit import GENESIS_HASH, AuditEvent, compute_row_hash

AuditLine = dict[str, Any]
"""One record of the file chain: {"event": {...}, "prev_hash": str, "row_hash": str}."""

RUNBOOK = "docs/runbooks/part11-audit-mirror.md"
"""What QA does when the Part 11 database did not answer an audit append (P23, OJ17 (a))."""

_log = logging.getLogger(__name__)


class Part11Error(RuntimeError):
    """The database refused a Part 11 record, or disagrees with the file chain."""


class Part11Unanswered(Part11Error):
    """The database did not answer an audit append in time. Nothing was written to the file chain; the company's
    audit writes fail until it answers, and QA follows `RUNBOOK`."""


def asyncpg_dsn(database_url: str) -> str:
    """The asyncpg form of a SQLAlchemy URL (postgresql+asyncpg://… → postgresql://…)."""
    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


class _NoAnswer(TimeoutError):
    """The caller's wait ended first; the call was cancelled (`_Loop.run`)."""


class _Loop:
    """A private event loop on its own thread, so synchronous callers (the audit chain, sync routes) can use asyncpg
    whether or not a loop is already running in theirs."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, name="part11-db", daemon=True).start()

    def run(self, coro: Coroutine[Any, Any, Any], timeout: float = 30) -> Any:
        """The coroutine's result, waited for at most `timeout` seconds. When the wait ends first, the coroutine is
        cancelled and `_NoAnswer` is raised. The cancel stops it at its next await (a statement in flight is
        cancelled on the server and its transaction rolled back), but it does not undo a COMMIT already sent; an
        audit append's COMMIT runs in a task the cancel does not reach (`_commit`)."""
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        done, _ = concurrent.futures.wait([future], timeout)
        if not done and future.cancel():
            raise _NoAnswer(f"no answer within {timeout:g} s")
        return future.result()  # done, or done just now: its own result or exception


_INSERT_AUDIT = """
    INSERT INTO audit_events (tenant_id, seq, occurred_at, actor, action, resource_type, resource_id,
                              before, after, reason, request_id, prev_hash, row_hash)
    VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9::jsonb, $10, $11, $12, $13)
"""
_LOCK_TENANT = "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))"
_HEAD = "SELECT seq, row_hash FROM audit_events WHERE tenant_id = $1 ORDER BY seq DESC LIMIT 1"


def _begin(statement: float, lock: float) -> str:
    """BEGIN, with the server's own bounds for this transaction (SET LOCAL: they end with it): each statement, each
    lock wait, and the transaction left open and idle. PostgreSQL 16 has no transaction_timeout, and none of these
    ends a COMMIT already in flight: the head read covers that (`Part11Store._settle`)."""
    def ms(seconds: float) -> int:
        return max(1, round(seconds * 1000))
    return (f"BEGIN ISOLATION LEVEL READ COMMITTED; SET LOCAL statement_timeout = {ms(statement)}; "
            f"SET LOCAL lock_timeout = {ms(lock)}; SET LOCAL idle_in_transaction_session_timeout = {ms(statement)}")


async def _hand_back(pool: Any, conn: Any, tenant: str, seq: int, after: str) -> None:
    """Give the append's connection back to the pool once its transaction has ended (`_end`, or its COMMIT); `after`
    names what decides the append, for the log. The pool resets the connection first (one more round trip, within
    `connect_timeout`), in a task of its own that the caller's cancel does not reach: a cancel ends only this wait, and
    the reset's error is logged by the store whenever it comes (asyncpg's own `shield` drops it once its waiter is
    cancelled, and asyncio would report it, naming no company). When the reset fails or runs out of time, the append's
    own outcome stands: the reset says nothing about the record, and its error would replace a refusal ("already
    holds", "does not link") with a timeout or a lost connection that QA reads as both chains agreeing."""
    def logged(release: asyncio.Future[None]) -> None:
        if not release.cancelled() and (exc := release.exception()) is not None:
            _log.warning("part11: %s audit event %s: the pool's reset of its connection failed (%s) after %s", tenant,
                         seq, _said(exc), after)

    release = asyncio.ensure_future(pool.release(conn))
    release.add_done_callback(logged)
    with contextlib.suppress(Exception):  # logged above
        await asyncio.shield(release)


def _outcome(attempt: dict[str, Any], exc: BaseException) -> str:
    """What decides an append that ended with `exc` (`_hand_back`'s log line)."""
    if attempt["committed"]:
        return "the database answered its COMMIT"
    if attempt["refused"] is not None:
        return "the database's refusal, which stands"
    if isinstance(exc, asyncio.CancelledError) or attempt["commit_sent"]:
        return "an append that ended without its COMMIT's answer; the head read decides"
    return f"the append's own error: {_said(exc)}"


def _commit_failed(tenant: str, seq: int, commit: asyncio.Future[None]) -> None:
    """The COMMIT task's error, logged whenever it comes (its done callback): once the caller's cancel has ended
    `_mirror`'s wait for it, nothing else reads it, and asyncio would report it naming no company."""
    if not commit.cancelled() and (exc := commit.exception()) is not None:
        _log.warning("part11: %s audit event %s: its COMMIT failed (%s)", tenant, seq, _said(exc))


def _answered(tenant: str, seq: int, cause: BaseException) -> None:
    _log.warning("part11: %s audit event %s: the database answered its COMMIT, then %s; its file line is written",
                 tenant, seq, _said(cause))


async def _end(conn: Any, bound: float) -> None:
    """End a transaction that failed or was given up: ROLLBACK once the server has answered asyncpg's cancel of the
    statement in flight, within `bound`; otherwise close the connection, and the server rolls back what it has not
    committed. Never a COMMIT. The caller's cancel, when it comes meanwhile, closes the connection too and is raised,
    so the append ends cancelled and leaves no error for asyncio to report ("Task exception was never retrieved")."""
    try:
        async with asyncio.timeout(bound):
            await conn.execute("ROLLBACK")
    except BaseException as exc:  # no answer, the connection gone, or the caller's cancel
        with contextlib.suppress(Exception):  # nothing more can be sent on it; closed, it is back in the pool
            conn.terminate()
        if isinstance(exc, asyncio.CancelledError):
            raise


def _head_of(row: Any) -> tuple[int, str]:
    return (int(row["seq"]), row["row_hash"].strip()) if row else (0, GENESIS_HASH)


def _said(exc: BaseException) -> str:
    text = str(exc)
    if isinstance(exc, _NoAnswer):
        return text
    return f"{type(exc).__name__}: {text}" if text else type(exc).__name__


def _no_answer(exc: BaseException) -> bool:
    """A timeout on either side: the client's (connect, a free connection) or the server's (57014 statement timeout,
    55P03 lock timeout)."""
    return isinstance(exc, TimeoutError) or getattr(exc, "sqlstate", None) in ("57014", "55P03")


def _not_taken(tenant: str, seq: int, why: str) -> str:
    return (f"the Part 11 database did not take {tenant} audit event {seq} ({why}): nothing was written, to the database "
            f"or the file chain ({RUNBOOK})")


def _not_in_time(tenant: str, seq: int, why: str) -> str:
    """An append that ended before its COMMIT because the database did not answer: it holds nothing of it."""
    return (f"the Part 11 database did not answer in time ({why}): {tenant} audit event {seq} was not written, to the "
            f"database or the file chain; {tenant}'s audit writes fail until it answers ({RUNBOOK})")


def _ahead(tenant: str, head_seq: int, seq: int) -> str:
    return (f"the database already holds {tenant} audit event {head_seq}, the file chain is at {seq}: a commit that "
            "landed after its append gave up, a file line lost after the database took its event (its write failed, "
            "or the API stopped between the two), or a file chain changed outside the platform; nothing was written, "
            f"and {tenant}'s audit writes stop until QA has checked ({RUNBOOK})")


def _after(head_seq: int, record: AuditLine, earlier: Callable[[int], list[AuditLine]]) -> list[AuditLine]:
    """The file chain's records after the database's last one (`head_seq`), ending with the append's own."""
    seq = int(record["event"]["seq"])
    return [*(earlier(head_seq + 1) if head_seq < seq - 1 else []), record]


def _unlinked(tenant: str, head_hash: str, lines: list[AuditLine]) -> str | None:
    """The refusal when `lines` (`_after`) do not link to the database's last row (`head_hash`) and on, one to the
    next: the two chains differ before the append's event. None when they link."""
    expected = head_hash
    for line in lines:
        if line["prev_hash"] != expected:
            return (f"{tenant} audit event {line['event']['seq']} does not link to the database's chain (prev "
                    f"{line['prev_hash'][:12]}…, expected {expected[:12]}…): the two chains differ before it, one of them "
                    f"changed outside the platform; nothing was written, and {tenant}'s audit writes stop until QA has "
                    f"checked ({RUNBOOK})")
        expected = line["row_hash"]
    return None


def _refuse(attempt: dict[str, Any], refusal: str) -> NoReturn:
    """The database's refusal of the append, recorded before it is raised: when the caller's wait ends while the
    transaction is still being ended, `mirror_audit` and `_settle` raise the refusal, not a timeout."""
    attempt["refused"] = refusal
    raise Part11Error(refusal)


async def _commit(conn: Any, tenant: str, seq: int, attempt: dict[str, Any]) -> None:
    """The append's COMMIT, run as a task of its own that `_mirror` waits for through `asyncio.shield`: the caller's
    cancel ends that wait, never this task, so the COMMIT's answer is recorded in `attempt` as soon as the store's
    thread reads it, also when the caller gave up just before it came or as it came. (Awaited directly, a cancel
    queued before the answer is read makes asyncpg drop it, and one queued as it is read replaces it with
    CancelledError.) `attempt["ended"]` is set once it ends, its answer read or lost (`_settle` waits for it)."""
    try:
        status = await conn.execute("COMMIT")
        if status != "COMMIT":  # the server rolled the transaction back (a statement in it had failed)
            _refuse(attempt, _not_taken(tenant, seq, f"it answered the COMMIT with {status}"))
        attempt["committed"] = True  # the database holds exactly this record: nothing after this undoes it
    finally:
        attempt["ended"].set()


class Part11Store:
    """The production database's Part 11 tables, used by the API's own login (no superuser, no owner).

    A call waits at most `timeout` seconds for the database (30 s, as before P23) and is then cancelled. An audit
    append also bounds its transaction on the server: each statement by `statement_timeout`, each lock wait by
    `lock_timeout`, and the transaction left open and idle by `statement_timeout`, so a transaction stuck on the server
    ends there by itself well within the caller's wait; a connection is made, or taken from the pool, within
    `connect_timeout`. An append the caller gave up on before its COMMIT was answered, or whose COMMIT failed, is
    settled by one head read within `head_read_timeout` more (`mirror_audit`)."""

    def __init__(self, database_url: str, *, timeout: float = 30.0, statement_timeout: float = 5.0,
                 lock_timeout: float = 5.0, connect_timeout: float = 5.0, head_read_timeout: float = 10.0) -> None:
        bounds = (statement_timeout, lock_timeout, connect_timeout)
        if min(bounds) <= 0 or max(bounds) >= timeout or connect_timeout >= head_read_timeout:
            raise ValueError("the database's own bounds must be shorter than the caller's wait: statement_timeout, "
                             "lock_timeout and connect_timeout below timeout, and connect_timeout below head_read_timeout")
        self._dsn = asyncpg_dsn(database_url)
        self._loop = _Loop()
        self._pool: Any = None
        self._timeout = timeout
        self._statement_timeout = statement_timeout
        self._lock_timeout = lock_timeout
        self._connect_timeout = connect_timeout
        self._head_read_timeout = head_read_timeout

    # --- connection ------------------------------------------------------------------------------------------

    async def _connection_pool(self) -> Any:
        import asyncpg

        if self._pool is None:
            self._pool = await asyncpg.create_pool(self._dsn, min_size=0, max_size=4, timeout=self._connect_timeout)
        return self._pool

    async def _tenant(self, conn: Any, slug: str) -> uuid.UUID:
        """The tenant's UUID, created on first use; and the transaction scoped to it (row-level security)."""
        await conn.execute("INSERT INTO tenants (slug, tenancy_mode) VALUES ($1, 'onprem-single') ON CONFLICT (slug) DO NOTHING",
                           slug)
        tenant = await conn.fetchval("SELECT id FROM tenants WHERE slug = $1", slug)
        await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(tenant))
        return tenant

    def ping(self) -> None:
        """Fails unless the database answers with the Part 11 tables in place (checked when the API starts)."""
        async def go() -> None:
            async with (await self._connection_pool()).acquire() as conn:
                missing = [t for t in ("tenants", "users", "signatures", "audit_events")
                           if await conn.fetchval("SELECT to_regclass($1)", t) is None]
                if missing:
                    raise Part11Error(f"the Part 11 database lacks {', '.join(missing)}: run 'postgres.sh migrate'")
        self._loop.run(go(), self._timeout)

    # --- audit ------------------------------------------------------------------------------------------------

    def mirror_audit(self, tenant: str, record: AuditLine, earlier: Callable[[int], list[AuditLine]]) -> None:
        """Copy `record` (and first any earlier records the database lacks, from `earlier(from_seq)`) into
        `audit_events`, in one transaction. Raises Part11Error when the database is ahead of the file chain or its
        last row does not link to `record`: the chain was changed outside the platform, or a commit landed after its
        append gave up.

        Returning lets the file chain write its line; raising writes none (`modeler_project.audit.AuditLog.append`).
        A COMMIT the database answered with COMMIT is final: the store records the answer whenever its thread reads
        it (`_commit`), also when the caller's wait ended just before or as it came, and an error after it (the pool's
        reset of the connection failing or running out of time, the caller's wait ending meanwhile) does not undo it:
        the call returns. A refusal is recorded before it is raised (`_refuse`), so it stays the refusal when the
        caller's wait ends while the transaction is being ended, or when the pool's reset of the connection fails
        after it (`_hand_back`).
        When the transaction ended before its COMMIT, the database holds nothing of it: a statement or lock timeout
        (on the server) or no connection within `connect_timeout` fails with `Part11Unanswered`; no connection at all
        (an OSError: a refused connection) is raised as it came, after a log line that names the company, the event and
        `RUNBOOK`; anything else (a statement refused, the connection lost, the server's own bound on an idle
        transaction, which closes the connection) fails with Part11Error ("did not take …") naming it. When the
        caller's wait ended, or the COMMIT was sent and then failed, before the database's answer was recorded, the
        COMMIT may have landed: one head read decides (`_settle`). The store logs the error of the COMMIT, and of the
        pool's reset of the connection, naming the company and the event, whenever it comes, also once nobody waits
        for it any more (`_commit_failed`, `_hand_back`).

        Every failure is logged with the attempted record (its action, resource, actor, time and row_hash): the error
        names only the company and the event number, and QA needs the action to check whether its change is in place
        (`RUNBOOK` §3.3)."""
        try:
            self._append(tenant, record, earlier)
        except Exception as exc:
            event = record["event"]
            _log.error("part11: %s audit event %s was not written to the file chain (action %s on %s %s by %s at %s, "
                       "row_hash %s): %s; QA: %s", tenant, event.get("seq"), event.get("action"), event.get("resource_type"),
                       event.get("resource_id"), event.get("actor"), event.get("occurred_at"), record["row_hash"], _said(exc),
                       RUNBOOK)
            raise

    def _append(self, tenant: str, record: AuditLine, earlier: Callable[[int], list[AuditLine]]) -> None:
        # "ended": set on the store's thread once no COMMIT can follow, or the COMMIT's answer was read or lost
        attempt: dict[str, Any] = {"commit_sent": False, "committed": False, "refused": None, "ended": threading.Event()}
        seq = record["event"]["seq"]
        try:
            self._loop.run(self._mirror(tenant, record, earlier, attempt), self._timeout)
            return
        except Part11Error:  # the mirror's own refusal, before its COMMIT, or a COMMIT the database rolled back
            raise
        except _NoAnswer as exc:
            if attempt["refused"] is not None:  # refused, and the caller's wait ended while the transaction was ended
                raise Part11Error(attempt["refused"]) from exc
            cause: BaseException = exc
        except Exception as exc:
            if not attempt["commit_sent"]:  # rolled back, or never begun: the database holds nothing of it
                if _no_answer(exc):
                    raise Part11Unanswered(_not_in_time(tenant, seq, _said(exc))) from exc
                if isinstance(exc, OSError):  # no connection: nothing was sent; raised as it came, as before P23
                    _log.error("part11: no connection to the Part 11 database for %s audit event %s (%s): nothing was "
                               "written, to the database or the file chain; QA: %s", tenant, seq, _said(exc), RUNBOOK)
                    raise
                raise Part11Error(_not_taken(tenant, seq, _said(exc))) from exc
            cause = exc
        if attempt["committed"]:  # set on the store's thread once the database answered COMMIT: True is final (False
            # may still turn True after a cancel, which only queues the append's cancel: `_settle` looks again)
            _answered(tenant, seq, cause)
            return
        self._settle(tenant, record, earlier, cause, attempt)

    async def _mirror(self, tenant: str, record: AuditLine, earlier: Callable[[int], list[AuditLine]],
                      attempt: dict[str, Any]) -> None:
        seq = int(record["event"]["seq"])
        pool = await self._connection_pool()
        conn = await pool.acquire(timeout=self._connect_timeout)
        commit: asyncio.Future[None] | None = None
        try:
            await conn.execute(_begin(self._statement_timeout, self._lock_timeout))
            tenant_id = await self._tenant(conn, tenant)
            await conn.execute(_LOCK_TENANT, str(tenant_id))
            head_seq, head_hash = _head_of(await conn.fetchrow(_HEAD, tenant_id))
            if head_seq >= seq:
                _refuse(attempt, _ahead(tenant, head_seq, seq))
            lines = _after(head_seq, record, earlier)
            if refusal := _unlinked(tenant, head_hash, lines):
                _refuse(attempt, refusal)
            for line in lines:
                await conn.execute(_INSERT_AUDIT, *_audit_row(tenant_id, line))
            attempt["commit_sent"] = True  # from here on the outcome is the database's to tell
            commit = asyncio.ensure_future(_commit(conn, tenant, seq, attempt))
            commit.add_done_callback(lambda task: _commit_failed(tenant, seq, task))  # its error logged, whenever
            await asyncio.shield(commit)  # the caller's cancel ends this wait, not the COMMIT (`_commit`)
        except BaseException as exc:
            if commit is None:  # ended before its COMMIT: none was sent, and none will be
                attempt["ended"].set()
            elif not commit.done():  # the caller gave up while the COMMIT was in flight: its answer is still
                # recorded when it comes, and nothing else is sent on the connection meanwhile
                await asyncio.wait({commit}, timeout=self._connect_timeout)
            if not attempt["committed"]:  # (a COMMIT answered meanwhile has ended the transaction)
                await _end(conn, self._connect_timeout)
            await _hand_back(pool, conn, tenant, seq, _outcome(attempt, exc))
            raise
        await _hand_back(pool, conn, tenant, seq, "the database answered its COMMIT")  # which is final (`mirror_audit`)

    def _settle(self, tenant: str, record: AuditLine, earlier: Callable[[int], list[AuditLine]], cause: BaseException,
                attempt: dict[str, Any]) -> None:
        """An append whose COMMIT may have landed: one head read says whether the database holds it. It goes on only
        when the database holds exactly this record (same seq and row_hash), or when the store has learnt meanwhile
        that the database answered its COMMIT; then the file chain writes the line it computed itself. Otherwise
        nothing is written and the append fails: with the database's refusal when the store has learnt one meanwhile;
        "already holds" when the database holds another event at this seq or past it; "does not link" when its last
        event is not the file chain's (`_unlinked`), so the two chains differ before this one; else "did not take".

        `attempt` is read again once the head read has ended, whatever it answered: the caller's cancel only queues the
        append's cancel on the store's loop, and neither the COMMIT (`_commit`) nor a refusal (`_refuse`) is lost to
        it, so the store may record the database's answer after `mirror_audit` looked. The head read runs on that same
        thread, waiting for the company's lock, which the append's transaction holds until the server has ended it:
        an answer the server sent is read meanwhile. A head read that fails without that wait (refused at once: too
        many connections, the database shutting down) shows nothing of the kind, so when it fails and the COMMIT was
        sent, the store waits, until `head_read_timeout` has passed, for the COMMIT to end (`attempt["ended"]`): its
        answer read, or the connection closed once `_mirror` stopped waiting for it, `connect_timeout` after the
        cancel. The outcome stays unknown only when the head read fails and the COMMIT's answer has not been read by
        then (the database stopped between its COMMIT and its answer, or did not answer it within `connect_timeout`
        of the cancel, or the store's thread was held up for all of `head_read_timeout`), or the COMMIT failed with an
        error, which does not say whether it landed (`_commit_failed` logs it): that fails with
        `Part11Unanswered` ("did not answer whether it holds"). An append that ended before its COMMIT, whose head read
        fails, fails as one the database did not answer in time ("did not answer in time … was not written")."""
        event, seq = record["event"], int(record["event"]["seq"])
        deadline = time.monotonic() + self._head_read_timeout
        unanswered: Exception | None = None
        try:
            head = self.audit_head(tenant)
        except Exception as exc:  # noqa: BLE001 - decided below, once `attempt` is final
            head, unanswered = (0, GENESIS_HASH), exc  # this head is not read
        if unanswered is not None and attempt["commit_sent"]:  # the COMMIT's answer may yet be read (above)
            attempt["ended"].wait(max(0.0, deadline - time.monotonic()))
        if attempt["committed"]:
            _answered(tenant, seq, cause)
            return
        if attempt["refused"] is not None:  # the database refused it, and the store learnt so after `mirror_audit` looked
            raise Part11Error(attempt["refused"]) from cause
        if unanswered is not None and not attempt["commit_sent"] and attempt["ended"].is_set():  # no COMMIT was sent
            raise Part11Unanswered(_not_in_time(tenant, seq, _said(cause))) from unanswered
        if unanswered is not None:
            _log.error("part11: no answer whether the database holds %s audit event %s (action %s on %s %s, occurred_at %s, "
                       "row_hash %s): %s; the head read: %s. Nothing was written to the file chain; QA: %s", tenant, seq,
                       event.get("action"), event.get("resource_type"), event.get("resource_id"), event.get("occurred_at"),
                       record["row_hash"], _said(cause), _said(unanswered), RUNBOOK)
            raise Part11Unanswered(
                f"the Part 11 database did not answer whether it holds {tenant} audit event {seq} ({_said(cause)}; the "
                f"head read: {_said(unanswered)}): the event was not written to the file chain, and if the database holds "
                f"it, every later audit write of {tenant} stops with 'already holds'; QA follows {RUNBOOK}") from unanswered
        if head == (seq, record["row_hash"]):
            _log.warning("part11: %s audit event %s committed after its append gave up (%s); the head read found it, "
                         "so its file line is written", tenant, seq, _said(cause))
            return
        if head[0] >= seq:
            _log.error("part11: the database holds %s audit event %s, not the append's (row_hash %s); QA: %s",
                       tenant, head[0], record["row_hash"], RUNBOOK)
            raise Part11Error(_ahead(tenant, head[0], seq)) from cause
        if refusal := _unlinked(tenant, head[1], _after(head[0], record, earlier)):  # the chains differ before it
            raise Part11Error(refusal) from cause
        raise Part11Error(_not_taken(tenant, seq, _said(cause))) from cause

    def audit_head(self, tenant: str) -> tuple[int, str]:
        """The tenant's last audit event in the database, as (seq, row_hash); (0, GENESIS_HASH) when it holds none.

        Read in a transaction of its own that first takes the tenant's advisory lock, as an append does, under a
        `lock_timeout`: an append whose transaction is still open holds that lock, so this waits for its COMMIT or
        ROLLBACK and then reads what it left (READ COMMITTED, the head in a statement after the lock). It writes
        nothing: the transaction ends with ROLLBACK, also the tenant row a first append may still be inserting
        (INSERT … ON CONFLICT waits for that one; a plain SELECT would not see it). It uses a connection of its own,
        since the pool's may all be held by appends that were given up. Raises when the database does not answer
        within `head_read_timeout`."""
        return self._loop.run(self._head(tenant), self._head_read_timeout)

    async def _head(self, tenant: str) -> tuple[int, str]:
        import asyncpg

        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._head_read_timeout * 0.9  # its own answer comes before the caller's wait ends
        conn = None
        try:
            async with asyncio.timeout_at(deadline):
                conn = await asyncpg.connect(self._dsn, timeout=self._connect_timeout)
                left = (deadline - loop.time()) * 0.9  # the server's own bounds end first (55P03, 57014)
                await conn.execute(_begin(left, left))
                tenant_id = await self._tenant(conn, tenant)
                await conn.execute(_LOCK_TENANT, str(tenant_id))
                head = await conn.fetchrow(_HEAD, tenant_id)
                await conn.execute("ROLLBACK")
        finally:
            if conn is not None:
                conn.terminate()
        return _head_of(head)

    # --- signatures -------------------------------------------------------------------------------------------

    def record_signature(self, tenant: str, *, signature_id: str, signer_subject: str, printed_name: str, meaning: str,
                         signed_at: datetime, record_type: str, record_id: str, record_sha256: str, auth_method: str) -> None:
        """One signature row (its signer upserted into `users` by token subject); a signature is recorded once."""
        async def go() -> None:
            async with (await self._connection_pool()).acquire() as conn, conn.transaction():
                tenant_id = await self._tenant(conn, tenant)
                signer = await conn.fetchval(
                    """INSERT INTO users (tenant_id, oidc_subject, printed_name) VALUES ($1, $2, $3)
                       ON CONFLICT (tenant_id, oidc_subject) DO UPDATE SET printed_name = EXCLUDED.printed_name
                       RETURNING id""", tenant_id, signer_subject, printed_name)
                await conn.execute(
                    """INSERT INTO signatures (id, tenant_id, signer_id, printed_name, meaning, signed_at, record_type,
                                               record_id, record_sha256, auth_method)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)""",
                    uuid.UUID(signature_id), tenant_id, signer, printed_name, meaning, signed_at, record_type, record_id,
                    record_sha256, auth_method)
        self._loop.run(go(), self._timeout)

    # --- verification -----------------------------------------------------------------------------------------

    def tenants(self) -> list[str]:
        """Every tenant the database knows, by name (`tenants.slug`)."""
        async def go() -> list[str]:
            async with (await self._connection_pool()).acquire() as conn:
                return [row["slug"] for row in await conn.fetch("SELECT slug FROM tenants")]
        return self._loop.run(go(), self._timeout)

    def audit_rows(self, tenant: str) -> list[AuditLine]:
        """The tenant's chain as the database holds it, in the file chain's line shape."""
        async def go() -> list[AuditLine]:
            async with (await self._connection_pool()).acquire() as conn, conn.transaction():
                tenant_id = await self._tenant(conn, tenant)
                rows = await conn.fetch("SELECT * FROM audit_events WHERE tenant_id = $1 ORDER BY seq", tenant_id)
            return [_line(tenant, row) for row in rows]
        return self._loop.run(go(), self._timeout)

    def verify(self, tenant: str, file_lines: Iterable[AuditLine],
               reread: Callable[[], Iterable[AuditLine]] | None = None) -> list[str]:
        """Problems with the tenant's Part 11 copy: none when the database chain recomputes, holds every file record
        with the same hashes (prev_hash and row_hash) and event, and holds no event the file chain lacks, past its end
        (P23: a commit that landed after its append gave up) or within it (a line removed from the file chain). The
        company's lock is taken first, as the head read does (`audit_head`): an audit write still in flight
        holds it, and its COMMIT may land after an unlocked read, so the rows are read once it has ended; a lock not
        taken in time is a problem too. `file_lines` is read before the database; `reread`, when given, reads the file
        chain again after it, so an event appended meanwhile is not taken for one the file chain lacks."""
        problems: list[str] = []
        try:
            self.audit_head(tenant)
        except Exception as exc:  # noqa: BLE001 - reported: the rest of the check still says what it can
            problems.append(f"{tenant}: an audit write may still be in flight (the company's lock was not taken: "
                            f"{_said(exc)}): run verify again; if this stays, see {RUNBOOK}")
        rows, expected = self.audit_rows(tenant), GENESIS_HASH
        for row in rows:
            event = AuditEvent(**row["event"])
            if row["prev_hash"] != expected or row["row_hash"] != compute_row_hash(row["prev_hash"], event):
                problems.append(f"{tenant}: database audit event {event.seq} does not recompute")
                break
            expected = row["row_hash"]
        by_seq = {row["event"]["seq"]: row for row in rows}
        seen: set[int] = set()
        for line in file_lines:
            seq = line["event"]["seq"]
            seen.add(seq)
            held = by_seq.get(seq)
            if held is None:
                problems.append(f"{tenant}: file audit event {seq} is not in the database")
            elif ((held["prev_hash"], held["row_hash"]) != (line["prev_hash"], line["row_hash"])
                  or held["event"] != _normal(line["event"])):
                problems.append(f"{tenant}: file audit event {seq} differs from the database's copy")
        lacking = [row for row in rows if row["event"]["seq"] not in seen]
        if lacking:
            in_file = {line["event"]["seq"]: line["row_hash"] for line in reread()} if reread is not None else {}
            problems += [f"{tenant}: database audit event {row['event']['seq']} (row_hash {row['row_hash']}) is not in the "
                         f"file chain: see {RUNBOOK}" for row in lacking if in_file.get(row["event"]["seq"]) != row["row_hash"]]
        return problems


def _audit_row(tenant_id: uuid.UUID, line: AuditLine) -> tuple[Any, ...]:
    event = line["event"]
    return (tenant_id, int(event["seq"]), datetime.fromisoformat(event["occurred_at"]), event["actor"], event["action"],
            event["resource_type"], event["resource_id"], _json(event.get("before")), _json(event.get("after")),
            event.get("reason"), event.get("request_id"), line["prev_hash"], line["row_hash"])


def _json(value: Any) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False, default=str)


def _normal(event: dict[str, Any]) -> dict[str, Any]:
    """An event as JSON round-trips it (what the database's jsonb gives back)."""
    return json.loads(json.dumps(event, ensure_ascii=False, default=str))


def _line(tenant: str, row: Any) -> AuditLine:
    event = {"tenant_id": tenant, "seq": row["seq"], "occurred_at": row["occurred_at"].isoformat(), "actor": row["actor"],
             "action": row["action"], "resource_type": row["resource_type"], "resource_id": row["resource_id"],
             "before": json.loads(row["before"]) if row["before"] is not None else None,
             "after": json.loads(row["after"]) if row["after"] is not None else None,
             "reason": row["reason"], "request_id": row["request_id"]}
    return {"event": event, "prev_hash": row["prev_hash"].strip(), "row_hash": row["row_hash"].strip()}


def read_file_chain(path: Path) -> list[AuditLine]:
    """A tenant's file chain (`<read_root>/<tenant>/audit.jsonl`), line by line."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def verify_all(read_root: Path, database_url: str) -> tuple[int, list[str]]:
    """Every tenant's Part 11 copy against its file chain: (tenants checked, problems). The tenants are those with a
    file chain and those the database knows, so a company whose file chain is missing has each of its database events
    reported as one the file chain lacks."""
    store = Part11Store(database_url)
    tenants = sorted({p.parent.name for p in read_root.glob("*/audit.jsonl")} | set(store.tenants()))
    problems: list[str] = []
    for tenant in tenants:
        path = read_root / tenant / "audit.jsonl"
        problems += store.verify(tenant, read_file_chain(path), reread=lambda path=path: read_file_chain(path))
    return len(tenants), problems
