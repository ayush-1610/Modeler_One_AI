"""Part 11 records in PostgreSQL (production readiness P2; docs/plans/2026-10-15-part11-records-postgres.md).

Against a real PostgreSQL 16 set up by deploy/server/postgres.sh, used through the API's own login (`modeler`), as in
production. Skipped where there is no PostgreSQL 16 or under root (initdb refuses it); GitHub's runners have it.
- every audit event reaches the database with the file chain's own hashes, and `verify` finds nothing wrong;
- the pilot's history (events written before the switch) is copied first, in order;
- when the database refuses, the file is not written and the action fails;
- a file line rewritten after the fact is reported by `verify`; a file chain behind the database stops the append;
- a signature taken through the API is a row, once;
- a database that does not answer in time (plan 2026-11-28-one-journey P23, ST-04, OJ17 (a)): a commit that lands
  after the caller gave up is found by the head read, and the next append works with the chain equal to the database's
  hashes; a head read started while another transaction holds the company's lock waits for it and answers exactly; an
  append cancelled before its COMMIT leaves both chains unchanged; a head read that gets no answer, and a database that
  does not answer at all, fail with the runbook's error, and a commit that landed unseen stops the company and is
  reported by `verify`, never copied into the file chain; a COMMIT the database answered goes on whatever befalls the
  connection after it, also when the caller's wait ends before, as or after the store reads its answer and the head
  read gets no answer, and one it answered with a rollback writes nothing; a refusal stays the refusal when the pool's
  reset of the connection fails after it, or when the caller's wait ends while the transaction is being ended; an
  append given up before its link check, on a file chain that does not link, says "does not link"; the server's
  statement, lock and idle bounds each end an append; `verify` reads once a write in flight has ended, says so when it
  has not, and reads the file chain again so an event appended meanwhile is not reported;
- a head read refused at once waits for the answer of a COMMIT still in flight; a COMMIT the store stopped waiting for
  is logged with its error by the store, not by asyncio; an append given up before its COMMIT says nothing was
  written, though its head read gets no answer; a reset that fails after a COMMIT answered once the caller's wait
  ended is not logged as an error that stands; a reset the caller's wait ends during, which then fails, is logged by
  the store, not by asyncio; `verify` reports a line removed within the file chain and a changed prev_hash, and every
  event of a company whose file chain is missing; a difference below the file chain's last event stops no write;
  "already holds" names a file line lost after the database took its event.
"""

from __future__ import annotations

import asyncio
import asyncio.selector_events
import concurrent.futures
import contextlib
import errno
import gc
import json
import logging
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import threading
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from modeler_project import FileProjectStore
from modeler_storage.audit import AuditEvent, compute_row_hash
from modeler_storage.part11 import (
    _INSERT_AUDIT,
    RUNBOOK,
    Part11Error,
    Part11Store,
    Part11Unanswered,
    _audit_row,
    asyncpg_dsn,
    read_file_chain,
    verify_all,
)

pytestmark = pytest.mark.req("T-05", "T-06")

ROOT = Path(__file__).resolve().parents[3]


def _pg_bin() -> Path | None:
    candidates = [Path("/usr/lib/postgresql/16/bin")]
    if found := shutil.which("pg_config"):
        candidates.insert(0, Path(subprocess.run([found, "--bindir"], capture_output=True, text=True, check=False).stdout.strip()))
    return next((p for p in candidates if (p / "initdb").exists()), None)


PG_BIN = _pg_bin()
pytestmark = [pytestmark, pytest.mark.skipif(PG_BIN is None or os.geteuid() == 0,
                                             reason="needs PostgreSQL 16 binaries and an ordinary account")]


@pytest.fixture(scope="module")
def cluster(tmp_path_factory):
    """The cluster: the API's login URL, the superuser's (for the simulations that change the server), its data."""
    home = tmp_path_factory.mktemp("pg")
    repo = home / "repo"
    shutil.copytree(ROOT / "deploy" / "server", repo / "deploy" / "server")
    shutil.copytree(ROOT / "services" / "api" / "migrations", repo / "services" / "api" / "migrations")
    (repo / "services" / "engine-worker" / "golden").mkdir(parents=True)
    shutil.copy(ROOT / "services" / "engine-worker" / "golden" / "catalog.json", repo / "services" / "engine-worker" / "golden")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "MODELER_REPO": str(repo), "MODELER_POSTGRES_BIN": str(PG_BIN),
           "MODELER_POSTGRES_PORT": str(port), "MODELER_DATA": str(home / "data"), "MODELER_LOGS": str(home / "logs"),
           "MODELER_SECRETS_FILE": str(home / "none")}
    script = repo / "deploy" / "server" / "postgres.sh"
    installed = subprocess.run(["bash", str(script), "install"], env=env, capture_output=True, text=True, timeout=300, check=False)
    assert installed.returncode == 0, installed.stderr
    secrets = home / "modeler-postgres" / "secrets"
    superuser = f"postgresql://postgres:{(secrets / 'postgres.pass').read_text()}@127.0.0.1:{port}/modeler"
    _on_the_server(superuser, "CREATE DATABASE modeler_template TEMPLATE modeler")  # as installed, before any test
    yield {"url": f"postgresql+asyncpg://modeler:{(secrets / 'modeler.pass').read_text()}@127.0.0.1:{port}/modeler",
           "superuser": superuser, "data": home / "modeler-postgres" / "data"}
    subprocess.run(["bash", str(script), "stop"], env=env, capture_output=True, timeout=120, check=False)


def _on_the_server(superuser: str, statement: str) -> None:
    """One statement as the superuser, from the server's `postgres` database (a CREATE DATABASE)."""
    import asyncpg

    async def run() -> None:
        conn = await asyncpg.connect(superuser.rsplit("/", 1)[0] + "/postgres")
        try:
            await conn.execute(statement)
        finally:
            await conn.close()

    asyncio.run(run())


@pytest.fixture(scope="module")
def database_url(cluster):
    return cluster["url"]


@pytest.fixture
def own_database(cluster) -> str:
    """The API's login to a database of the test's own, as installed: `verify_all` checks every company the database
    knows, so a test of it must not see the other tests' companies."""
    name = f"modeler_{uuid.uuid4().hex[:12]}"
    _on_the_server(cluster["superuser"], f"CREATE DATABASE {name} TEMPLATE modeler_template")
    return cluster["url"].rsplit("/", 1)[0] + f"/{name}"


def _append(store: FileProjectStore, tenant: str, n: int) -> None:
    for i in range(n):
        store.audit(tenant).append(actor="u1", action="test.event", resource_type="project", resource_id=f"p-{i}",
                                   after={"value": i, "when": datetime(2026, 10, 15, tzinfo=UTC)}, reason="a test")


def test_audit_events_reach_the_database_with_the_file_chains_hashes(database_url, tmp_path):
    db = Part11Store(database_url)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "acme", 3)
    file_lines = read_file_chain(tmp_path / "acme" / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows("acme")] == [line["row_hash"] for line in file_lines]
    assert db.verify("acme", file_lines) == []
    assert store.audit("acme").verify() is None


def test_the_pilots_history_is_copied_first_in_order(database_url, tmp_path):
    _append(FileProjectStore(tmp_path), "pilot-co", 2)  # written before the switch: files only
    db = Part11Store(database_url)
    _append(FileProjectStore(tmp_path, audit_mirror=db.mirror_audit), "pilot-co", 1)
    assert [r["event"]["seq"] for r in db.audit_rows("pilot-co")] == [1, 2, 3]
    assert db.verify("pilot-co", read_file_chain(tmp_path / "pilot-co" / "audit.jsonl")) == []


def test_a_refusing_database_leaves_the_file_unwritten(database_url, tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        closed = s.getsockname()[1]
    nowhere = Part11Store(database_url.rsplit("@", 1)[0] + f"@127.0.0.1:{closed}/modeler")
    store = FileProjectStore(tmp_path, audit_mirror=nowhere.mirror_audit)
    with pytest.raises(OSError):
        _append(store, "down-co", 1)
    assert read_file_chain(tmp_path / "down-co" / "audit.jsonl") == []


def test_a_rewritten_file_line_is_reported_and_a_shortened_chain_stops(database_url, tmp_path):
    db = Part11Store(database_url)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "tamper-co", 3)
    path = tmp_path / "tamper-co" / "audit.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    second = json.loads(lines[1])
    second["event"]["actor"] = "someone-else"  # a rewrite after the fact (its own hash left as it was)
    path.write_text("\n".join([lines[0], json.dumps(second), lines[2]]) + "\n", encoding="utf-8")
    assert any("event 2 differs" in p for p in db.verify("tamper-co", read_file_chain(path)))
    path.write_text("\n".join(lines[:2]) + "\n", encoding="utf-8")  # the last event removed from the file
    with pytest.raises(Part11Error, match="already holds"):
        _append(store, "tamper-co", 1)


def test_a_signature_through_the_api_is_a_row_once(database_url, tmp_path, api_settings):
    from modeler_api.main import app

    api_settings(read_root=str(tmp_path), dev_auth=True, part11_store="postgres", database_url=database_url)
    body = {"meaning": "Approved", "record_type": "artifact", "record_id": "p1/plan-v1", "record_sha256": "c" * 64}
    with TestClient(app) as client:
        answer = client.post("/api/v1/projects/p1/signatures", json=body, headers={"Authorization": "Bearer dev"})
    assert answer.status_code == 201, answer.text
    db = Part11Store(database_url)

    async def rows():
        import asyncpg

        from modeler_storage.part11 import asyncpg_dsn

        conn = await asyncpg.connect(asyncpg_dsn(database_url))
        try:
            async with conn.transaction():
                await conn.execute("SELECT set_config('app.tenant_id', (SELECT id::text FROM tenants WHERE slug = 'dev'), true)")
                return await conn.fetch("SELECT id::text, record_id, auth_method, printed_name FROM signatures")
        finally:
            await conn.close()

    found = db._loop.run(rows())
    assert [(r["id"], r["record_id"]) for r in found] == [(answer.json()["signature_id"], "p1/plan-v1")]
    assert found[0]["auth_method"].startswith("oidc:") and found[0]["printed_name"] == "Dev User"
    with pytest.raises(Exception, match="duplicate key"):
        db.record_signature("dev", signature_id=answer.json()["signature_id"], signer_subject="dev-user",
                            printed_name="Dev User", meaning="Approved", signed_at=datetime.now(UTC), record_type="map",
                            record_id="p1/plan-v1", record_sha256="c" * 64, auth_method="oidc:loa2")


def test_the_verify_command_checks_every_tenant_with_the_deployments_settings(own_database, tmp_path, api_settings, capsys):
    from modeler_api.part11 import main

    db = Part11Store(own_database)
    _append(FileProjectStore(tmp_path, audit_mirror=db.mirror_audit), "cli-co", 2)
    api_settings(read_root=str(tmp_path), part11_store="postgres", database_url=own_database)
    assert main(["verify"]) == 0
    assert "1 tenant(s), OK" in capsys.readouterr().out


# --- P23: a database that does not answer in time ----------------------------------------------------------------

SHORT = dict(timeout=1.5, statement_timeout=0.5, lock_timeout=0.5, connect_timeout=0.5, head_read_timeout=3.0)
"""The store's bounds shortened for the simulations (the defaults are 30 s, 5 s, 5 s, 5 s and 10 s)."""


class _Session:
    """Another session of the API's login, on a loop of its own: the other transaction of a simulation."""

    def __init__(self, database_url: str) -> None:
        import asyncpg

        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.conn = self.run(asyncpg.connect(asyncpg_dsn(database_url)))

    def run(self, coro, timeout: float = 30):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    def execute(self, query: str, *args) -> None:
        self.run(self.conn.execute(query, *args))

    def fetchval(self, query: str, *args):
        return self.run(self.conn.fetchval(query, *args))

    def close(self) -> None:
        self.run(self.conn.close())
        self.loop.call_soon_threadsafe(self.loop.stop)


def _waiting_for_the_lock(database_url: str) -> int:
    watch = _Session(database_url)
    try:
        return watch.fetchval("SELECT count(*) FROM pg_stat_activity WHERE usename = 'modeler' AND wait_event_type = 'Lock' "
                              "AND wait_event = 'advisory'")
    finally:
        watch.close()


def _next_line(last: dict) -> dict:
    """The record after `last`, hashed as the file chain hashes it."""
    event = AuditEvent(tenant_id=last["event"]["tenant_id"], seq=last["event"]["seq"] + 1,
                       occurred_at=datetime.now(UTC).isoformat(), actor="u1", action="test.event", resource_type="project",
                       resource_id="p-late")
    return {"event": asdict(event), "prev_hash": last["row_hash"], "row_hash": compute_row_hash(last["row_hash"], event)}


def _on_the_mirrors_thread(monkeypatch, step):
    """Connection.execute with `step(query, run, conn)` around each call made on the store's own thread ("part11-db"),
    so a simulation can delay or hold the append's own statements, and the pool's reset of its connection; other
    sessions are left alone."""
    import asyncpg.connection

    real = asyncpg.connection.Connection.execute

    async def execute(self, query, *args, timeout=None):
        if threading.current_thread().name != "part11-db":
            return await real(self, query, *args, timeout=timeout)
        return await step(query, lambda: real(self, query, *args, timeout=timeout), self)

    monkeypatch.setattr(asyncpg.connection.Connection, "execute", execute)


def _is_commit(query: str) -> bool:
    """The append's COMMIT, however it is spelled ("COMMIT" here; asyncpg's `conn.transaction()` sends "COMMIT;")."""
    return query.strip().rstrip(";").strip().upper() == "COMMIT"


def _is_reset(query: str) -> bool:
    """The pool's reset of a connection handed back to it (asyncpg's `Connection.get_reset_query`)."""
    return "pg_advisory_unlock_all" in query


def _locking(other: _Session, tenant_id: str) -> concurrent.futures.Future:
    """On `other`'s loop: begin a transaction there and take the company's lock, so a head read gets no answer."""
    async def hold():
        await other.conn.execute("BEGIN")
        await other.conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", tenant_id)
    return asyncio.run_coroutine_threadsafe(hold(), other.loop)


def _take_the_lock(other: _Session, tenant_id: str):
    """`_locking`, awaited on the store's loop."""
    return asyncio.wrap_future(_locking(other, tenant_id))


def _is_rollback(query: str) -> bool:
    return query.strip().rstrip(";").strip().upper() == "ROLLBACK"


def _hold_the_stores_reader(monkeypatch, hold):
    """The store's thread runs `hold()` inside the first read of a socket once `hold.armed` is set, before it reads:
    asyncio's reader callback held up (the GIL, the CPU) with the bytes in the socket. `hold()` returns how many more
    passes of the loop that socket is then left unread, as if its bytes came that much later. Set before the store
    connects, since a transport takes its read callback when it is made."""
    late = {"transport": None, "passes": 0}
    for name in ("_read_ready__data_received", "_read_ready__get_buffer"):
        real = getattr(asyncio.selector_events._SelectorSocketTransport, name)

        def read(self, real=real):
            if threading.current_thread().name == "part11-db" and hold.armed:
                hold.armed = False
                late.update(transport=self, passes=hold())
            if self is late["transport"] and late["passes"] > 0:
                late["passes"] -= 1
                return None  # not read in this pass: the selector reports the socket again in the next
            return real(self)

        monkeypatch.setattr(asyncio.selector_events._SelectorSocketTransport, name, read)


def test_a_commit_that_lands_after_the_caller_gave_up_is_found_and_the_next_append_works(database_url, tmp_path, monkeypatch,
                                                                                         caplog):
    db = Part11Store(database_url, **SHORT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "late-co", 1)
    late = {"on": True, "held": 0}

    async def reply_late(query, run, conn):
        result = await run()
        if late["on"] and _is_commit(query):  # the COMMIT reached the database; its answer comes after the caller gave up
            late["held"] += 1
            await asyncio.sleep(10)
        return result

    _on_the_mirrors_thread(monkeypatch, reply_late)
    with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
        _append(store, "late-co", 1)  # before P23: TimeoutError, the file left at 1 and the database at 2
    late["on"] = False
    _append(store, "late-co", 1)  # before P23: "the database already holds late-co audit event 2", from then on
    lines = read_file_chain(tmp_path / "late-co" / "audit.jsonl")
    assert late["held"] == 1 and "late-co audit event 2 committed after its append gave up" in caplog.text
    assert [r["row_hash"] for r in db.audit_rows("late-co")] == [line["row_hash"] for line in lines] and len(lines) == 3
    assert db.verify("late-co", lines) == [] and store.audit("late-co").verify() is None


def test_a_head_read_started_while_a_transaction_holds_the_lock_waits_and_answers_exactly(database_url, tmp_path):
    db = Part11Store(database_url)  # the defaults: the head read waits up to 10 s
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    for tenant, ends in [("held-co", "COMMIT"), ("held-back-co", "ROLLBACK")]:
        _append(store, tenant, 2)
        lines = read_file_chain(tmp_path / tenant / "audit.jsonl")
        late = _next_line(lines[-1])
        other = _Session(database_url)
        answer: dict = {}
        try:  # the late transaction: the company's lock taken, the record in, not yet committed
            tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", tenant)
            other.execute("BEGIN")
            other.execute("SELECT set_config('app.tenant_id', $1, true)", tenant_id)
            other.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", tenant_id)
            other.execute(_INSERT_AUDIT, *_audit_row(uuid.UUID(tenant_id), late))
            reader = threading.Thread(target=lambda tenant=tenant, answer=answer: answer.update(head=db.audit_head(tenant)))
            reader.start()
            time.sleep(1.0)
            assert reader.is_alive() and _waiting_for_the_lock(database_url) == 1  # it waits for the late transaction
            other.execute(ends)
            reader.join(10)
        finally:
            other.close()
        assert answer["head"] == ((3, late["row_hash"]) if ends == "COMMIT" else (2, lines[-1]["row_hash"])), tenant
    assert [r["event"]["seq"] for r in db.audit_rows("held-back-co")] == [1, 2]  # the head read wrote nothing


def test_an_append_cancelled_before_its_commit_leaves_both_chains_unchanged(database_url, tmp_path, monkeypatch):
    _append(FileProjectStore(tmp_path), "cancel-co", 4)  # the history from before the switch: files only
    db = Part11Store(database_url, **(SHORT | {"statement_timeout": 1.0}))
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    slow = {"on": True}

    async def slow_inserts(query, run, conn):
        if slow["on"] and "INSERT INTO audit_events" in query:
            await asyncio.sleep(0.4)  # the platform slow between statements: 5 inserts outlast the caller's 1.5 s
        return await run()

    _on_the_mirrors_thread(monkeypatch, slow_inserts)
    with pytest.raises(Part11Error, match="did not take cancel-co audit event 5") as raised:
        _append(store, "cancel-co", 1)
    assert not isinstance(raised.value, Part11Unanswered)  # the head read answered: the database holds none of it
    assert len(read_file_chain(tmp_path / "cancel-co" / "audit.jsonl")) == 4 and db.audit_rows("cancel-co") == []
    slow["on"] = False
    time.sleep(1.5)  # before P23 the abandoned transaction would commit here, with nobody waiting
    assert db.audit_rows("cancel-co") == []
    _append(store, "cancel-co", 1)
    lines = read_file_chain(tmp_path / "cancel-co" / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows("cancel-co")] == [line["row_hash"] for line in lines] and len(lines) == 5
    assert db.verify("cancel-co", lines) == []


def test_a_head_read_that_gets_no_answer_fails_with_the_runbooks_error_and_a_commit_landed_unseen_stops_the_company(
        own_database, tmp_path, monkeypatch, caplog, api_settings, capsys):
    database_url = own_database  # the verify command below checks every company of the database
    db = Part11Store(database_url, **SHORT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "silent-co", 1)
    other = _Session(database_url)
    tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", "silent-co")
    late = {"on": True}

    async def held_after_commit(query, run, conn):
        result = await run()
        if late["on"] and _is_commit(query):  # it landed; another transaction takes the company's lock; the answer is late
            late["on"] = False
            await _take_the_lock(other, tenant_id)
            await asyncio.sleep(10)
        return result

    _on_the_mirrors_thread(monkeypatch, held_after_commit)
    try:
        with caplog.at_level(logging.ERROR, logger="modeler_storage.part11"), \
                pytest.raises(Part11Unanswered, match=re.escape(RUNBOOK)) as raised:
            _append(store, "silent-co", 1)
    finally:
        other.execute("ROLLBACK")
        other.close()
    assert "did not answer whether it holds silent-co audit event 2" in str(raised.value)
    path = tmp_path / "silent-co" / "audit.jsonl"
    rows = db.audit_rows("silent-co")
    assert len(read_file_chain(path)) == 1 and len(rows) == 2  # the residual of OJ17 (a): the database holds event 2
    assert rows[1]["row_hash"] in caplog.text  # the log names the attempt, so QA can match the database's row
    assert db.verify("silent-co", read_file_chain(path)) == [
        f"silent-co: database audit event 2 (row_hash {rows[1]['row_hash']}) is not in the file chain: see {RUNBOOK}"]
    from modeler_api.part11 import main

    api_settings(read_root=str(tmp_path), part11_store="postgres", database_url=database_url)
    assert main(["verify"]) == 1 and "database audit event 2" in capsys.readouterr().out  # the nightly check says so
    with pytest.raises(Part11Error, match=f"already holds silent-co audit event 2.*{re.escape(RUNBOOK)}"):
        _append(store, "silent-co", 1)  # the company stops, with the runbook named, until QA has checked
    assert len(read_file_chain(path)) == 1  # no database row was copied into the file chain


def test_a_database_that_does_not_answer_fails_with_the_runbooks_error_and_writes_no_line(database_url, tmp_path):
    with socket.socket() as hole:
        hole.bind(("127.0.0.1", 0))
        hole.listen(16)  # the kernel accepts the connection; nothing ever answers
        nowhere = Part11Store(database_url.rsplit("@", 1)[0] + f"@127.0.0.1:{hole.getsockname()[1]}/modeler", **SHORT)
        started = time.monotonic()
        with pytest.raises(Part11Unanswered, match=re.escape(RUNBOOK)):
            _append(FileProjectStore(tmp_path, audit_mirror=nowhere.mirror_audit), "hole-co", 1)
    assert time.monotonic() - started < SHORT["timeout"]
    assert read_file_chain(tmp_path / "hole-co" / "audit.jsonl") == []


def test_the_database_ends_an_append_it_holds_up_by_its_own_bounds(database_url, tmp_path, monkeypatch):
    db = Part11Store(database_url, **(SHORT | {"lock_timeout": 0.3}))
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "bound-co", 1)
    other = _Session(database_url)
    try:  # another transaction holds the company's lock: the append's lock wait ends on the server, after lock_timeout
        tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", "bound-co")
        other.execute("BEGIN")
        other.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", tenant_id)
        started = time.monotonic()
        with pytest.raises(Part11Unanswered, match="did not answer in time .*LockNotAvailableError.* was not written"):
            _append(store, "bound-co", 1)
        assert time.monotonic() - started < SHORT["timeout"]  # the server's bound, not the caller's wait
    finally:
        other.execute("ROLLBACK")
        other.close()
    idle = {"on": True}

    async def idle_in_transaction(query, run, conn):
        if idle["on"] and "INSERT INTO audit_events" in query:
            idle["on"] = False
            await asyncio.sleep(1.0)  # the platform stalls inside the transaction, past the server's 0.5 s idle bound
        return await run()

    _on_the_mirrors_thread(monkeypatch, idle_in_transaction)
    with pytest.raises(Part11Error, match=f"did not take bound-co audit event 2 .*nothing was written.*{re.escape(RUNBOOK)}"):
        _append(store, "bound-co", 1)  # the server ended the transaction left idle: it rolled back
    lines = read_file_chain(tmp_path / "bound-co" / "audit.jsonl")
    assert len(lines) == 1 and [r["row_hash"] for r in db.audit_rows("bound-co")] == [lines[0]["row_hash"]]
    _append(store, "bound-co", 1)
    lines = read_file_chain(tmp_path / "bound-co" / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows("bound-co")] == [line["row_hash"] for line in lines] and len(lines) == 2


def test_the_databases_statement_bound_ends_a_statement_the_server_holds_up(database_url, tmp_path):
    bounds = dict(timeout=1.5, statement_timeout=0.3, lock_timeout=1.2, connect_timeout=0.5, head_read_timeout=3.0)
    db = Part11Store(database_url, **bounds)  # the statement bound the shortest: it, not the lock bound, ends the wait
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "stmt-co", 1)
    other = _Session(database_url)
    try:  # another transaction holds the company's lock: the append's statement waiting for it is held up on the server
        tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", "stmt-co")
        other.execute("BEGIN")
        other.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", tenant_id)
        started = time.monotonic()
        with pytest.raises(Part11Unanswered, match="did not answer in time .QueryCanceledError: canceling statement due to "
                                                   "statement timeout.: stmt-co audit event 2 was not written"):
            _append(store, "stmt-co", 1)
        assert time.monotonic() - started < bounds["lock_timeout"]  # without the statement bound: the lock bound, 1.2 s
    finally:
        other.execute("ROLLBACK")
        other.close()
    lines = read_file_chain(tmp_path / "stmt-co" / "audit.jsonl")
    assert len(lines) == 1 and [r["row_hash"] for r in db.audit_rows("stmt-co")] == [lines[0]["row_hash"]]


LATE_WAIT = dict(timeout=2.0, statement_timeout=1.5, lock_timeout=0.5, connect_timeout=1.5, head_read_timeout=3.0)
"""Bounds under which the caller's wait (2 s) ends while the pool's reset of the connection still runs (within 1.5 s)."""


@pytest.mark.parametrize("then", ["the connection is lost", "the server stops answering", "the caller's wait ends"])
def test_an_append_whose_commit_the_database_answered_goes_on_whatever_befalls_the_connection_after(
        database_url, tmp_path, monkeypatch, caplog, then):
    bounds = LATE_WAIT if then == "the caller's wait ends" else SHORT
    tenant = {"the connection is lost": "lost-co", "the server stops answering": "stall-co"}.get(then, "wait-co")
    db = Part11Store(database_url, **bounds)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, tenant, 1)
    other = _Session(database_url)
    tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", tenant)
    seen = {"commit": None, "reset": False}

    async def after_the_commit(query, run, conn):
        if seen["commit"] is None and _is_commit(query):
            if then == "the caller's wait ends":
                await asyncio.sleep(1.0)  # the platform slow before its COMMIT (within the server's idle bound)
            seen["commit"] = await run()  # the database answers the COMMIT
            return seen["commit"]
        if seen["commit"] and not seen["reset"] and _is_reset(query):  # the pool resets the connection it gets back
            seen["reset"] = True
            await _take_the_lock(other, tenant_id)  # from now on a head read gets no answer
            if then == "the connection is lost":
                pid = conn.get_server_pid()
                await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(
                    other.conn.fetchval("SELECT pg_terminate_backend($1, 5000)", pid), other.loop))
            elif then == "the server stops answering":
                await asyncio.sleep(bounds["connect_timeout"] + 2)  # the pool's bound on the reset ends this
            else:
                await asyncio.sleep(bounds["connect_timeout"] - 0.1)  # within the pool's bound, past the caller's wait
        return await run()

    _on_the_mirrors_thread(monkeypatch, after_the_commit)
    try:
        with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
            _append(store, tenant, 1)  # before: a head read that gets no answer, Part11Unanswered, and no file line
    finally:
        other.execute("ROLLBACK")
        other.close()
    assert seen == {"commit": "COMMIT", "reset": True}
    said = ("the database answered its COMMIT, then no answer within 2 s" if then == "the caller's wait ends" else
            "the pool's reset of its connection failed (")  # the store's line, for a reset that failed after the COMMIT
    assert f"{tenant} audit event 2: {said}" in caplog.text
    _append(store, tenant, 1)  # before: "the database already holds ... audit event 2", from then on
    lines = read_file_chain(tmp_path / tenant / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows(tenant)] == [line["row_hash"] for line in lines] and len(lines) == 3
    assert db.verify(tenant, lines) == [] and store.audit(tenant).verify() is None


@pytest.mark.parametrize("held", ["after the store handled the answer", "before the store reads the answer",
                                  "as the store reads the answer", "until the append has handled the cancel"])
def test_a_commit_answered_as_the_callers_wait_ends_goes_on_though_the_head_read_gets_no_answer(database_url, tmp_path,
                                                                                                monkeypatch, caplog, held):
    tenant = {"after the store handled the answer": "race-co", "before the store reads the answer": "race-before-co",
              "as the store reads the answer": "race-reading-co",
              "until the append has handled the cancel": "race-late-co"}[held]
    db = Part11Store(database_url, **SHORT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    asked, real_head, seen = threading.Event(), db.audit_head, {"commit": None, "held": False}

    def hold_with_the_answer_in_the_socket():  # the database has committed (its answer is in the socket, unread), and
        _locking(other, tenant_id).result(5)  # another session takes the company's lock: a head read gets no answer
        seen["held"] = True
        asked.wait(10)  # the store's thread is held up (the GIL, the CPU) until the caller has queued its cancel
        return 5 if held == "until the append has handled the cancel" else 0  # then the answer read that much later:
        # without the wait for the COMMIT, the append's ROLLBACK, sent meanwhile, closes the connection and loses it

    hold_with_the_answer_in_the_socket.armed = False
    _hold_the_stores_reader(monkeypatch, hold_with_the_answer_in_the_socket)  # before the store connects
    _append(store, tenant, 1)
    other = _Session(database_url)
    tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", tenant)

    def audit_head(tenant):  # the caller has queued its cancel, looked whether the COMMIT was answered (not yet) and
        asked.set()  # asks the head read
        return real_head(tenant)

    def before_the_loop_reads(conn):  # the loop's next pass, after the COMMIT is sent: held before it polls the socket
        select.select([conn._transport.get_extra_info("socket").fileno()], [], [], 5)  # until the answer has come
        hold_with_the_answer_in_the_socket()

    async def held_up_with_the_answer(query, run, conn):
        if seen["commit"] is not None or not _is_commit(query):
            return await run()
        if held == "before the store reads the answer":  # the cancel runs before the reader: awaited directly, asyncpg
            asyncio.get_running_loop().call_soon(before_the_loop_reads, conn)  # drops the answer of a cancelled wait
        else:  # the reader hands the answer over with the cancel queued before the append's wakeup (awaited directly,
            hold_with_the_answer_in_the_socket.armed = held != "after the store handled the answer"  # CancelledError
            # instead), or reads it only once the append has handled the cancel
        seen["commit"] = result = await run()
        if held == "after the store handled the answer":  # the database answered the COMMIT
            await _take_the_lock(other, tenant_id)  # from now on a head read gets no answer
            seen["held"] = True
            asked.wait(10)  # the store's thread is held up with the answer, past the caller's look
        return result

    monkeypatch.setattr(db, "audit_head", audit_head)
    _on_the_mirrors_thread(monkeypatch, held_up_with_the_answer)
    try:
        with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
            _append(store, tenant, 1)  # before: Part11Unanswered "did not answer whether it holds", no file line
    finally:
        other.execute("ROLLBACK")
        other.close()
    assert seen["held"] and asked.is_set()
    if held == "after the store handled the answer":
        assert seen["commit"] == "COMMIT"
    assert f"{tenant} audit event 2: the database answered its COMMIT, then no answer within 1.5 s" in caplog.text
    _append(store, tenant, 1)  # before: "the database already holds ... audit event 2", from then on
    lines = read_file_chain(tmp_path / tenant / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows(tenant)] == [line["row_hash"] for line in lines] and len(lines) == 3
    assert db.verify(tenant, lines) == [] and store.audit(tenant).verify() is None


@pytest.mark.parametrize("then", ["the server stops answering", "the connection is lost"])
def test_a_refusal_stays_the_refusal_when_the_pools_reset_of_the_connection_fails_after_it(database_url, tmp_path,
                                                                                           monkeypatch, caplog, then):
    db = Part11Store(database_url, **SHORT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    word = "stall" if then == "the server stops answering" else "lost"
    ahead, unlinked = f"ahead-{word}-co", f"link-{word}-co"
    _append(store, ahead, 3)
    ahead_path = tmp_path / ahead / "audit.jsonl"
    ahead_path.write_text("\n".join(ahead_path.read_text(encoding="utf-8").splitlines()[:2]) + "\n", encoding="utf-8")
    _append(store, unlinked, 2)  # the database is ahead of the first company's file chain; the second's last line is
    link_path = tmp_path / unlinked / "audit.jsonl"  # changed outside the platform, so its next event does not link
    first, last = (json.loads(line) for line in link_path.read_text(encoding="utf-8").splitlines())
    last["row_hash"] = "0" * 52 + last["row_hash"][-12:]
    link_path.write_text("\n".join([json.dumps(first), json.dumps(last)]) + "\n", encoding="utf-8")
    other = _Session(database_url)
    armed = {"on": False, "resets": 0}

    async def the_reset_fails(query, run, conn):
        if armed["on"] and _is_reset(query):  # the pool resets the connection the refused append hands back
            armed["on"], armed["resets"] = False, armed["resets"] + 1
            if then == "the connection is lost":
                await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(
                    other.conn.fetchval("SELECT pg_terminate_backend($1, 5000)", conn.get_server_pid()), other.loop))
            else:
                await asyncio.sleep(SHORT["connect_timeout"] + 0.5)  # the pool's bound on the reset ends this
        return await run()

    _on_the_mirrors_thread(monkeypatch, the_reset_fails)
    try:
        for tenant, refusal in [(ahead, f"the database already holds {ahead} audit event 3"),
                                (unlinked, f"{unlinked} audit event 3 does not link to the database's chain")]:
            held = db.audit_rows(tenant)
            armed["on"] = True
            caplog.clear()
            with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"), \
                    pytest.raises(Part11Error, match=re.escape(refusal)) as raised:
                _append(store, tenant, 1)  # before: "did not answer in time (TimeoutError) … was not written" or "did
                # not take … (ConnectionDoesNotExistError …): nothing was written", which QA reads as both chains agreeing
            assert not isinstance(raised.value, Part11Unanswered) and not armed["on"], tenant
            assert f"{tenant} audit event 3: the pool's reset of its connection failed" in caplog.text
            assert db.audit_rows(tenant) == held and len(read_file_chain(tmp_path / tenant / "audit.jsonl")) == 2
    finally:
        other.close()
    assert armed["resets"] == 2
    third = db.audit_rows(ahead)[2]["row_hash"]
    assert db.verify(ahead, read_file_chain(ahead_path)) == [  # the two chains disagree, and QA is told so
        f"{ahead}: database audit event 3 (row_hash {third}) is not in the file chain: see {RUNBOOK}"]


def _unlink_the_last_line(path: Path) -> None:
    """The file chain's last line changed outside the platform (its row_hash), so the next event does not link."""
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    lines[-1]["row_hash"] = "0" * 52 + lines[-1]["row_hash"][-12:]
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")


@pytest.mark.parametrize("refusal", ["already holds", "does not link"])
def test_a_refusal_stays_the_refusal_when_the_callers_wait_ends_while_the_transaction_is_ended(database_url, tmp_path,
                                                                                                monkeypatch, refusal):
    bounds = SHORT | {"statement_timeout": 1.0}  # the server's idle bound past the platform's slow spells below
    db = Part11Store(database_url, **bounds)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    tenant = "tail-ahead-co" if refusal == "already holds" else "tail-link-co"
    _append(store, tenant, 3 if refusal == "already holds" else 2)
    path = tmp_path / tenant / "audit.jsonl"
    if refusal == "already holds":  # the database is ahead of the file chain
        path.write_text("\n".join(path.read_text(encoding="utf-8").splitlines()[:2]) + "\n", encoding="utf-8")
    else:  # the file chain's last line was changed outside the platform
        _unlink_the_last_line(path)
    held = db.audit_rows(tenant)
    other = _Session(database_url)
    tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", tenant)
    seen = {"slow": 4, "lock": False, "refused": None, "reset": False}

    async def slow_then_a_long_tail(query, run, conn):
        if seen["slow"] > 0:  # BEGIN…, the tenant row, its scope, the company's lock: the platform slow, 1 s in all
            seen["slow"] -= 1
            await asyncio.sleep(0.25)
            seen["lock"] = seen["lock"] or "pg_advisory_xact_lock" in query
        elif seen["lock"] and seen["refused"] is None and _is_rollback(query):  # the lock taken, and no INSERT: refused
            seen["refused"] = time.monotonic()
            _take_the_lock(other, tenant_id)  # queued behind the append's lock: from its ROLLBACK on a head read gets
            await asyncio.sleep(0.4)  # no answer; the ROLLBACK slow (within `_end`'s bound), so is the pool's reset
        elif seen["refused"] and not seen["reset"] and _is_reset(query):
            seen["reset"] = True
            await asyncio.sleep(0.4)  # within the pool's bound: the two end past the caller's wait
        return await run()

    _on_the_mirrors_thread(monkeypatch, slow_then_a_long_tail)
    words = f"already holds {tenant} audit event 3" if refusal == "already holds" else f"{tenant} audit event 3 does not link"
    try:
        started = time.monotonic()
        with pytest.raises(Part11Error, match=f"{words}.*{re.escape(RUNBOOK)}") as raised:
            _append(store, tenant, 1)  # before: Part11Unanswered "did not answer whether it holds", which QA reads as
            # not known, while the database had refused
    finally:
        other.execute("ROLLBACK")
        other.close()
    assert not isinstance(raised.value, Part11Unanswered)
    assert seen["refused"] - started < bounds["timeout"] and seen["reset"]  # refused before the caller's wait ended
    assert db.audit_rows(tenant) == held and len(read_file_chain(path)) == 2
    assert db.verify(tenant, read_file_chain(path))  # the two chains disagree, and QA is told so


def test_an_append_given_up_before_its_link_check_on_a_file_chain_that_does_not_link_says_so(database_url, tmp_path,
                                                                                             monkeypatch):
    db = Part11Store(database_url, **(SHORT | {"statement_timeout": 1.0}))  # the idle bound past the slow spells
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "gaveup-link-co", 2)
    path = tmp_path / "gaveup-link-co" / "audit.jsonl"
    _unlink_the_last_line(path)
    held = db.audit_rows("gaveup-link-co")
    seen = {"slow": 4, "lock": False}

    async def slow(query, run, conn):
        if seen["slow"] > 0:  # BEGIN…, the tenant row, its scope, the company's lock: 1.8 s, past the caller's 1.5 s
            seen["slow"] -= 1
            await asyncio.sleep(0.45)
            seen["lock"] = seen["lock"] or "pg_advisory_xact_lock" in query
        return await run()

    _on_the_mirrors_thread(monkeypatch, slow)
    with pytest.raises(Part11Error, match=f"gaveup-link-co audit event 3 does not link.*{re.escape(RUNBOOK)}") as raised:
        _append(store, "gaveup-link-co", 1)  # before: "did not take … nothing was written", which QA reads as both
        # chains agreeing, and the redo then failed with "does not link", which the runbook did not cover
    assert not isinstance(raised.value, Part11Unanswered) and not seen["lock"]  # given up before the append's link check
    assert db.audit_rows("gaveup-link-co") == held and len(read_file_chain(path)) == 2
    assert db.verify("gaveup-link-co", read_file_chain(path)) == [
        "gaveup-link-co: file audit event 2 differs from the database's copy"]
    seen["slow"] = 0
    with pytest.raises(Part11Error, match="gaveup-link-co audit event 3 does not link"):
        _append(store, "gaveup-link-co", 1)  # the company's writes stay stopped until QA has checked


def test_a_commit_the_database_answers_with_a_rollback_writes_nothing(database_url, tmp_path, monkeypatch):
    db = Part11Store(database_url, **SHORT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "rolled-co", 1)
    spoil = {"on": True}

    async def a_statement_fails_unseen(query, run, conn):
        if spoil["on"] and _is_commit(query):  # a statement of the transaction fails and its error is lost
            spoil["on"] = False
            with contextlib.suppress(Exception):
                await conn.execute("SELECT 1 / 0")
        return await run()  # the server answers the COMMIT of an aborted transaction with ROLLBACK

    _on_the_mirrors_thread(monkeypatch, a_statement_fails_unseen)
    with pytest.raises(Part11Error, match=f"did not take rolled-co audit event 2 .it answered the COMMIT with ROLLBACK.: "
                                          f"nothing was written.*{re.escape(RUNBOOK)}"):
        _append(store, "rolled-co", 1)  # before: the file line written, for an event the database does not hold
    lines = read_file_chain(tmp_path / "rolled-co" / "audit.jsonl")
    assert not spoil["on"] and len(lines) == 1 and [r["row_hash"] for r in db.audit_rows("rolled-co")] == [lines[0]["row_hash"]]
    _append(store, "rolled-co", 1)
    lines = read_file_chain(tmp_path / "rolled-co" / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows("rolled-co")] == [line["row_hash"] for line in lines] and len(lines) == 2


def test_verify_reads_once_a_write_in_flight_has_ended_and_says_so_when_it_has_not(database_url, tmp_path):
    db = Part11Store(database_url, **SHORT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "flight-co", 2)
    lines = read_file_chain(tmp_path / "flight-co" / "audit.jsonl")
    late = _next_line(lines[-1])
    other = _Session(database_url)
    found: dict = {}
    try:  # a write in flight (its COMMIT held up, say by storage that stalls): the company's lock taken, the record in
        tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", "flight-co")
        other.execute("BEGIN")
        other.execute("SELECT set_config('app.tenant_id', $1, true)", tenant_id)
        other.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", tenant_id)
        other.execute(_INSERT_AUDIT, *_audit_row(uuid.UUID(tenant_id), late))
        problems = db.verify("flight-co", lines)  # before: [] ("OK"), and the COMMIT could still land after it
        assert len(problems) == 1 and problems[0].startswith("flight-co: an audit write may still be in flight (the "
                                                             "company's lock was not taken: ")
        assert problems[0].endswith(f"run verify again; if this stays, see {RUNBOOK}")
        reader = threading.Thread(target=lambda: found.update(problems=db.verify("flight-co", lines)))
        reader.start()
        time.sleep(1.0)
        assert reader.is_alive() and _waiting_for_the_lock(database_url) == 1  # verify waits for the write in flight
        other.execute("COMMIT")  # the write lands
        reader.join(10)
    finally:
        other.close()
    assert found["problems"] == [
        f"flight-co: database audit event 3 (row_hash {late['row_hash']}) is not in the file chain: see {RUNBOOK}"]


def test_verify_reads_the_file_chain_again_so_an_event_appended_meanwhile_is_not_reported(own_database, tmp_path,
                                                                                         monkeypatch):
    from modeler_storage import part11

    database_url = own_database  # verify_all checks every company of the database
    db = Part11Store(database_url)
    _append(FileProjectStore(tmp_path, audit_mirror=db.mirror_audit), "reread-co", 3)
    lines = read_file_chain(tmp_path / "reread-co" / "audit.jsonl")
    third = f"reread-co: database audit event 3 (row_hash {lines[2]['row_hash']}) is not in the file chain: see {RUNBOOK}"
    assert db.verify("reread-co", lines[:2]) == [third]  # the file chain read before the third append, not read again
    assert db.verify("reread-co", lines[:2], reread=lambda: lines) == []  # read again: the third is in it
    real, reads = part11.read_file_chain, []

    def read_before_the_third_append(path):  # verify_all's first read misses the event appended meanwhile
        reads.append(path)
        return real(path)[:2] if len(reads) == 1 else real(path)

    monkeypatch.setattr(part11, "read_file_chain", read_before_the_third_append)
    assert part11.verify_all(tmp_path, database_url) == (1, []) and len(reads) == 2


def _commits_stall(superuser: str, stalled: bool) -> None:
    """The database's storage stalls (`stalled`), or recovers: it takes each COMMIT and answers none until it recovers,
    as a synchronous standby that never answers makes it do. No statement_timeout ends that wait."""
    admin = _Session(superuser)
    try:
        admin.execute("ALTER SYSTEM SET synchronous_standby_names = 'nobody'" if stalled else
                      "ALTER SYSTEM RESET synchronous_standby_names")
        admin.execute("SELECT pg_reload_conf()")
    finally:
        admin.close()
    if stalled:
        time.sleep(0.5)  # the server has read its settings again


STALLED = dict(timeout=1.5, statement_timeout=1.0, lock_timeout=0.5, connect_timeout=1.2, head_read_timeout=3.0)
"""Bounds for a COMMIT the server holds up: the caller's wait ends at 1.5 s, the store waits for the COMMIT 1.2 s more."""


def test_a_head_read_refused_at_once_waits_for_the_answer_of_a_commit_still_in_flight(cluster, tmp_path, caplog):
    db = Part11Store(cluster["url"], **STALLED)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "refused-co", 1)  # the store's pool keeps its connection for the next append
    admin = _Session(cluster["superuser"])
    recovers = threading.Timer(1.9, _commits_stall, (cluster["superuser"], False))  # past the caller's wait, within
    try:  # the store's wait for its COMMIT
        admin.execute("ALTER ROLE modeler CONNECTION LIMIT 1")  # no new session of the API's login (max_connections
        _commits_stall(cluster["superuser"], True)  # reached, say): the head read is refused at once
        recovers.start()
        with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
            _append(store, "refused-co", 1)  # before: Part11Unanswered ("the head read: TooManyConnectionsError") at
            # 1.5 s and no file line, while the database answered COMMIT at 1.9 s and held the event
    finally:
        recovers.cancel()
        _commits_stall(cluster["superuser"], False)
        admin.execute("ALTER ROLE modeler CONNECTION LIMIT -1")
        admin.close()
    assert "refused-co audit event 2: the database answered its COMMIT, then no answer within 1.5 s" in caplog.text
    _append(store, "refused-co", 1)  # before: "the database already holds refused-co audit event 2", from then on
    lines = read_file_chain(tmp_path / "refused-co" / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows("refused-co")] == [line["row_hash"] for line in lines] and len(lines) == 3


def test_a_commit_the_store_stopped_waiting_for_is_logged_by_the_store_not_by_asyncio(cluster, tmp_path, caplog):
    db = Part11Store(cluster["url"], **STALLED)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "abandoned-co", 1)
    recovers = threading.Timer(3.0, _commits_stall, (cluster["superuser"], False))  # after the store closed the
    try:  # append's connection (1.5 + 1.2 s), within the head read, which waits for the company's lock
        _commits_stall(cluster["superuser"], True)
        recovers.start()
        with caplog.at_level(logging.WARNING):
            _append(store, "abandoned-co", 1)
            gc.collect()  # the COMMIT's task, which failed when its connection was closed, is collected
    finally:
        recovers.cancel()
        _commits_stall(cluster["superuser"], False)
    assert "abandoned-co audit event 2 committed after its append gave up" in caplog.text
    assert "Task exception was never retrieved" not in caplog.text  # before: asyncio's ERROR, naming no company
    assert ("abandoned-co audit event 2: its COMMIT failed (ConnectionDoesNotExistError: connection was closed in the "
            "middle of operation)") in caplog.text  # its connection closed by the store: before, in no line
    lines = read_file_chain(tmp_path / "abandoned-co" / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows("abandoned-co")] == [line["row_hash"] for line in lines] and len(lines) == 2


def test_an_append_given_up_before_its_commit_says_nothing_was_written_though_the_head_read_gets_no_answer(cluster,
                                                                                                          tmp_path):
    db = Part11Store(cluster["url"], **(SHORT | {"connect_timeout": 1.0}))
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "frozen-co", 1)  # the store's pool keeps its connection: the next append's BEGIN is sent at once
    admin = _Session(cluster["superuser"])
    backends = admin.run(admin.conn.fetch("SELECT pid FROM pg_stat_activity WHERE usename = 'modeler'"))
    admin.close()
    frozen = [int((cluster["data"] / "postmaster.pid").read_text().split()[0]), *(row["pid"] for row in backends)]
    for pid in frozen:  # the database's machine stalls: neither the session nor a new connection is answered
        os.kill(pid, signal.SIGSTOP)
    try:
        with pytest.raises(Part11Unanswered) as raised:
            _append(store, "frozen-co", 1)
    finally:
        for pid in frozen:
            os.kill(pid, signal.SIGCONT)
    assert str(raised.value).startswith("the Part 11 database did not answer in time (no answer within 1.5 s): frozen-co "
                                        "audit event 2 was not written, to the database or the file chain")  # before:
    # "did not answer whether it holds", which sends QA to wait for verify though no COMMIT was sent
    path = tmp_path / "frozen-co" / "audit.jsonl"
    assert len(read_file_chain(path)) == 1 and db.verify("frozen-co", read_file_chain(path)) == []
    _append(store, "frozen-co", 1)  # the next append goes on by itself
    lines = read_file_chain(path)
    assert [r["row_hash"] for r in db.audit_rows("frozen-co")] == [line["row_hash"] for line in lines] and len(lines) == 2


def test_a_reset_that_fails_after_a_commit_answered_once_the_callers_wait_ended_is_logged_as_harmless(database_url,
                                                                                                     tmp_path, monkeypatch,
                                                                                                     caplog):
    db = Part11Store(database_url, **LATE_WAIT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "reset-co", 1)
    other = _Session(database_url)
    tenant_id = other.fetchval("SELECT id::text FROM tenants WHERE slug = $1", "reset-co")
    seen = {"slow": 4, "commit": None, "reset": False, "locked": None}

    async def commit_late_then_lose_the_reset(query, run, conn):
        if seen["slow"] > 0:  # BEGIN…, the tenant row, its scope, the company's lock: the platform slow, 1.2 s in all
            seen["slow"] -= 1
            await asyncio.sleep(0.3)
        elif seen["commit"] is None and _is_commit(query):  # the COMMIT in flight as the caller's 2 s wait ends; its
            seen["locked"] = _locking(other, tenant_id)  # another session queues for the company's lock ahead of the
            # head read, which so gets no answer (PostgreSQL frees the lock before it sends the COMMIT's answer)
            await asyncio.sleep(1.1)  # answer comes within the store's wait for it (within the server's idle bound)
            seen["commit"] = await run()
            return seen["commit"]
        elif seen["commit"] and not seen["reset"] and _is_reset(query):  # the connection is lost as the pool resets it
            seen["reset"] = True
            await asyncio.wrap_future(seen["locked"])  # granted when the COMMIT ended the append's transaction
            await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(
                other.conn.fetchval("SELECT pg_terminate_backend($1, 5000)", conn.get_server_pid()), other.loop))
        return await run()

    _on_the_mirrors_thread(monkeypatch, commit_late_then_lose_the_reset)
    try:
        with caplog.at_level(logging.WARNING, logger="modeler_storage.part11"):
            _append(store, "reset-co", 1)
            deadline = time.monotonic() + 5
            while "reset of its connection failed" not in caplog.text and time.monotonic() < deadline:
                time.sleep(0.05)  # logged on the store's thread, which may end after the append returned
    finally:
        if seen["locked"] is not None:
            seen["locked"].result(5)
            other.execute("ROLLBACK")
        other.close()
    assert seen["commit"] == "COMMIT" and seen["reset"]
    assert "reset-co audit event 2: the database answered its COMMIT, then no answer within 2 s" in caplog.text
    assert re.search(r"reset-co audit event 2: the pool's reset of its connection failed \(.+\) after the database "
                     r"answered its COMMIT$", caplog.text, re.MULTILINE)
    assert "which stands" not in caplog.text  # before: "after the append's own error, which stands: CancelledError", for
    # an append that went on
    lines = read_file_chain(tmp_path / "reset-co" / "audit.jsonl")
    assert [r["row_hash"] for r in db.audit_rows("reset-co")] == [line["row_hash"] for line in lines] and len(lines) == 2


@pytest.mark.parametrize("after", ["its COMMIT was answered", "a refusal"])
def test_a_reset_the_callers_wait_ends_during_is_logged_by_the_store_not_by_asyncio(database_url, tmp_path, monkeypatch,
                                                                                   caplog, after):
    db = Part11Store(database_url, **LATE_WAIT)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    tenant = "reset-wait-co" if after == "its COMMIT was answered" else "reset-refused-co"
    _append(store, tenant, 1 if after == "its COMMIT was answered" else 3)
    path = tmp_path / tenant / "audit.jsonl"
    if after == "a refusal":  # the database is ahead of the file chain: the append is refused with "already holds"
        path.write_text("\n".join(path.read_text(encoding="utf-8").splitlines()[:2]) + "\n", encoding="utf-8")
    held = db.audit_rows(tenant)
    other = _Session(database_url)
    seen = {"begin": False, "reset": False}

    async def slow_then_the_reset_lost(query, run, conn):
        if not seen["begin"] and query.startswith("BEGIN ISOLATION"):  # the platform slow before the transaction: its
            seen["begin"] = True  # COMMIT, or its refusal's ROLLBACK, is answered at about 1.75 s of the caller's 2 s
            await asyncio.sleep(1.7)
        elif seen["begin"] and not seen["reset"] and _is_reset(query):  # the pool resets the connection it gets back
            seen["reset"] = True
            await asyncio.sleep(0.5)  # past the caller's wait, within the pool's bound; then the connection is lost
            await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(
                other.conn.fetchval("SELECT pg_terminate_backend($1, 5000)", conn.get_server_pid()), other.loop))
        return await run()

    _on_the_mirrors_thread(monkeypatch, slow_then_the_reset_lost)
    words = ("the database answered its COMMIT" if after == "its COMMIT was answered" else
             "the database's refusal, which stands")
    try:
        with caplog.at_level(logging.WARNING):
            if after == "its COMMIT was answered":
                _append(store, tenant, 1)
            else:
                with pytest.raises(Part11Error, match=f"the database already holds {tenant} audit event 3") as raised:
                    _append(store, tenant, 1)
                assert not isinstance(raised.value, Part11Unanswered)
                del raised  # its traceback holds the append's task
            deadline = time.monotonic() + 5
            while "reset of its connection failed" not in caplog.text and time.monotonic() < deadline:
                time.sleep(0.05)  # logged on the store's thread, once the reset has failed
            time.sleep(0.2)
            gc.collect()  # the reset's task collected: asyncio reports an error of it that nobody retrieved
    finally:
        other.close()
    assert seen == {"begin": True, "reset": True}
    assert re.search(rf"{tenant} audit event \d: the pool's reset of its connection failed \(.+\) after {words}$", caplog.text,
                     re.MULTILINE)  # before: no such line
    assert "Task exception was never retrieved" not in caplog.text  # before: asyncio's ERROR, naming no company
    lines, rows = read_file_chain(path), db.audit_rows(tenant)
    if after == "its COMMIT was answered":  # its answer read by the end of the caller's wait, or (the store's thread
        # held up past it) the head read found the record: either way its file line is written
        assert (f"{tenant} audit event 2: the database answered its COMMIT, then no answer within 2 s" in caplog.text
                or f"{tenant} audit event 2 committed after its append gave up (no answer within 2 s)" in caplog.text)
        assert [r["row_hash"] for r in rows] == [line["row_hash"] for line in lines] and len(lines) == 2
    else:
        assert rows == held and len(lines) == 2  # nothing was written


def test_verify_reports_every_event_of_a_company_whose_file_chain_is_missing(own_database, tmp_path):
    db = Part11Store(own_database)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "kept-co", 2)
    _append(store, "gone-co", 3)
    rows = db.audit_rows("gone-co")
    (tmp_path / "gone-co" / "audit.jsonl").unlink()  # removed outside the platform
    missing = [f"gone-co: database audit event {row['event']['seq']} (row_hash {row['row_hash']}) is not in the file "
               f"chain: see {RUNBOOK}" for row in rows]
    assert verify_all(tmp_path, own_database) == (2, missing)  # before: (1, []), "OK"
    tenants, problems = verify_all(tmp_path / "elsewhere", own_database)  # a read root with no file chain (a wrong
    assert (tenants, len(problems)) == (2, 5)  # MODELER_READ_ROOT, say): before (0, []), "OK"


def test_verify_reports_a_line_removed_within_the_file_chain_and_a_changed_prev_hash(own_database, tmp_path):
    database_url = own_database  # verify_all checks every company of the database
    db = Part11Store(database_url)
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    _append(store, "gap-co", 3)
    path = tmp_path / "gap-co" / "audit.jsonl"
    first, second, third = read_file_chain(path)
    path.write_text(json.dumps(first) + "\n" + json.dumps(third) + "\n", encoding="utf-8")  # line 2 removed
    assert verify_all(tmp_path, database_url) == (1, [  # before: (1, []), "OK" for two chains that differ
        f"gap-co: database audit event 2 (row_hash {second['row_hash']}) is not in the file chain: see {RUNBOOK}"])
    path.write_text("".join(json.dumps(line) + "\n" for line in (first, second | {"prev_hash": "f" * 64}, third)),
                    encoding="utf-8")  # line 2's prev_hash changed
    assert verify_all(tmp_path, database_url) == (1, ["gap-co: file audit event 2 differs from the database's copy"])


def test_a_difference_below_the_file_chains_last_event_is_reported_and_stops_no_write(own_database, tmp_path):
    """Only "already holds" and "does not link" stop a company's audit writes (the runbook's §4): a line removed from
    within the file chain, or a line edited with the last line's row_hash kept, is reported by verify, and the
    company's writes go on."""
    db = Part11Store(own_database)  # verify_all checks every company of the database
    store = FileProjectStore(tmp_path, audit_mirror=db.mirror_audit)
    for tenant in ("gap-co", "edit-co"):
        _append(store, tenant, 3)
    gap, edit = tmp_path / "gap-co" / "audit.jsonl", tmp_path / "edit-co" / "audit.jsonl"
    first, second, third = read_file_chain(gap)
    gap.write_text(json.dumps(first) + "\n" + json.dumps(third) + "\n", encoding="utf-8")  # line 2 removed
    lines = read_file_chain(edit)
    for line in lines[1:]:  # line 2's event and the last line's edited, their hashes kept
        line["event"]["actor"] = "someone-else"
    edit.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    for tenant in ("gap-co", "edit-co"):
        _append(store, tenant, 2)  # the runbook said: "that company's audit writes stay stopped"
    assert [line["event"]["seq"] for line in read_file_chain(gap)] == [1, 3, 4, 5]
    assert [row["event"]["seq"] for row in db.audit_rows("gap-co")] == [1, 2, 3, 4, 5]
    assert len(read_file_chain(edit)) == len(db.audit_rows("edit-co")) == 5
    assert verify_all(tmp_path, own_database) == (2, [
        "edit-co: file audit event 2 differs from the database's copy",
        "edit-co: file audit event 3 differs from the database's copy",
        f"gap-co: database audit event 2 (row_hash {second['row_hash']}) is not in the file chain: see {RUNBOOK}"])


def test_already_holds_names_a_file_line_lost_after_the_database_took_its_event(database_url, tmp_path):
    db = Part11Store(database_url)
    lost = {"on": False}

    def mirror_then_the_write_fails(tenant, record, earlier):  # the database takes the event, then the file chain's
        db.mirror_audit(tenant, record, earlier)  # own write of its line fails (`AuditLog.append` writes after this)
        if lost["on"]:
            lost["on"] = False
            raise OSError(errno.ENOSPC, "No space left on device")

    store = FileProjectStore(tmp_path, audit_mirror=mirror_then_the_write_fails)
    _append(store, "full-co", 1)
    lost["on"] = True
    with pytest.raises(OSError, match="No space left"):
        _append(store, "full-co", 1)
    with pytest.raises(Part11Error, match="already holds full-co audit event 2.*a file line lost after the database took its "
                                          "event") as raised:  # before: only a late commit or a change outside the platform
        _append(store, "full-co", 1)
    assert "changed outside the platform" in str(raised.value) and RUNBOOK in str(raised.value)
    assert len(read_file_chain(tmp_path / "full-co" / "audit.jsonl")) == 1 and len(db.audit_rows("full-co")) == 2
