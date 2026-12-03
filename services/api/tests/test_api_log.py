"""The API's log on the server (deploy/server/run_modeler.sh), which QA reads for a failed Part 11 audit write
(docs/runbooks/part11-audit-mirror.md, plan 2026-11-28-one-journey P23):
- each start of the API writes a log of its own, named by when it started, and api.log points to the newest: nothing
  is renamed or emptied, so each line stays in the log of the API that wrote it, also one still ending its requests
  while the next starts; one start runs at a time; a stop waits for the API to end its requests;
- each line begins with its time, its level and its logger;
- a command run on the server that writes audit events (keycloak.sh connect, settings_rewrite) keeps the store's lines
  on a failed audit write in commands.log beside it, timed the same way.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

pytestmark = pytest.mark.req("T-05")

ROOT = Path(__file__).resolve().parents[3]

UV = """#!/bin/bash
# Stands for `uv run uvicorn …`: says how it was started, then listens on the API's port.
echo "uv $*"
exec python3 -c 'import socket, sys, time
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1]))); s.listen(); time.sleep(120)' "$@"
"""


SLOW_UV = """#!/bin/bash
# Stands for `uv run uvicorn …` as the API runs on a slow database: its startup (the Part 11 check) takes 2 s before its
# port answers, and on SIGTERM it ends a request in progress for 2 s before it exits; it logs a failed audit write at
# the end of each.
echo "uv $*"
exec python3 -c 'import signal, socket, sys, time
def logged(seq):
    print(time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime()), "ERROR modeler_storage.part11: part11: acme audit "
          f"event {seq} was not written to the file chain", flush=True)
def stop(*_):
    s.close(); time.sleep(2); logged(10); sys.exit(0)
signal.signal(signal.SIGTERM, stop)
time.sleep(2)
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1]))); s.listen(); logged(9); time.sleep(120)' "$@"
"""
API = "uvicorn modeler_api.main:app --host 0.0.0.0 --port {port}"  # how stop_modeler.sh and run_modeler.sh find it
TIME = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4}"  # how each line begins (api_logging.json)
NO_PKILL = "#!/bin/sh\n# stop_modeler.sh's pkill would also stop the processes it names elsewhere on this machine\n"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def _server(tmp_path: Path, uv: str) -> Iterator[tuple[Path, Path, dict[str, str]]]:
    """The server's scripts with a stand-in uv, the web answering already (only the API is started): the scripts' folder,
    the logs and the environment. Every API stand-in left is stopped at the end."""
    repo, home, logs = tmp_path / "repo", tmp_path / "home", tmp_path / "logs"
    shutil.copytree(ROOT / "deploy" / "server", repo / "deploy" / "server")
    (repo / "services" / "engine-worker" / "golden").mkdir(parents=True)
    shutil.copy(ROOT / "services" / "engine-worker" / "golden" / "catalog.json", repo / "services" / "engine-worker" / "golden")
    for name, text in (("uv", uv), ("pkill", NO_PKILL)):
        (home / ".local" / "bin").mkdir(parents=True, exist_ok=True)
        (home / ".local" / "bin" / name).write_text(text, encoding="utf-8")
        (home / ".local" / "bin" / name).chmod(0o755)
    api_port = _free_port()
    with socket.socket() as web:
        web.bind(("127.0.0.1", 0))
        web.listen()
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "MODELER_REPO": str(repo), "MODELER_DATA": str(tmp_path / "data"),
               "MODELER_LOGS": str(logs), "MODELER_SECRETS_FILE": str(home / "none"), "MODELER_API_PORT": str(api_port),
               "MODELER_WEB_PORT": str(web.getsockname()[1])}
        try:
            yield repo / "deploy" / "server", logs, env
        finally:
            subprocess.run(["/usr/bin/pkill", "-KILL", "-f", API.format(port=api_port)], check=False)


def _gone(env: dict[str, str]) -> None:
    """Wait until no API process of the port is left, as run_modeler.sh sees it."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and subprocess.run(
            ["pgrep", "-f", API.format(port=env["MODELER_API_PORT"])], capture_output=True, check=False).returncode == 0:
        time.sleep(0.05)


def _run(script: Path, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(script), *args], env=env, capture_output=True, text=True, timeout=90, check=False)


LOG = r"api\.\d{8}T\d{6}\.\d{3}Z\.log"  # one API start's log, named by when it started


def _logs(logs: Path) -> list[Path]:
    """Each API start's log, oldest first."""
    return sorted(p for p in logs.glob("api.*.log") if re.fullmatch(LOG, p.name))


def _closed(env: dict[str, str]) -> None:
    """Wait until the API's port no longer answers (an API told to stop closes it first)."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", int(env["MODELER_API_PORT"]))) != 0:
                return
        time.sleep(0.05)


def _says(path: Path, text: str) -> None:
    deadline = time.monotonic() + 10
    while text not in path.read_text(encoding="utf-8") and time.monotonic() < deadline:
        time.sleep(0.05)


def test_each_start_of_the_api_writes_its_own_log_and_api_log_points_to_the_newest(tmp_path):
    with _server(tmp_path, UV) as (scripts, logs, env):
        logs.mkdir()
        (logs / "api.log").write_text("a line of a start before this rule\n", encoding="utf-8")  # the old single log
        for start in (1, 2):
            done = _run(scripts / "run_modeler.sh", env=env)
            assert done.returncode == 0 and "starting API" in done.stdout, done.stdout + done.stderr
            os.kill(int((logs / "api.pid").read_text()), signal.SIGTERM)  # the API stops (a deploy, a crash)
            _gone(env)
            if start == 1:
                with (logs / "api.log").open("a", encoding="utf-8") as log:  # what the API logged meanwhile
                    log.write("2026-11-29T22:48:25+0000 ERROR modeler_storage.part11: part11: acme audit event 2 was "
                              "not written to the file chain (…)\n")
    first, second = _logs(logs)  # before: one api.log, emptied by each start
    assert "acme audit event 2 was not written" in first.read_text(encoding="utf-8")
    assert "acme audit event 2" not in second.read_text(encoding="utf-8")
    assert f"--log-config {scripts}/api_logging.json" in second.read_text(encoding="utf-8")
    assert (logs / "api.log").is_symlink() and (logs / "api.log").resolve() == second.resolve()
    [earlier] = logs.glob("api.*-earlier.log")  # the single log of the starts before this rule, kept whole
    assert earlier.read_text(encoding="utf-8") == "a line of a start before this rule\n"


def test_a_watchdog_run_while_a_start_is_under_way_leaves_it_to_that_start(tmp_path):
    """A watchdog run while a start by hand waits for the API's port (its startup takes up to 30 s on a slow database).
    Before: it saw the port closed and started a second API, which could not bind its port."""
    with _server(tmp_path, SLOW_UV) as (scripts, logs, env):
        first = subprocess.Popen(["bash", str(scripts / "run_modeler.sh")], env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
        deadline = time.monotonic() + 10
        while not ((logs / "api.log").exists() and (logs / "api.log").stat().st_size) and time.monotonic() < deadline:
            time.sleep(0.05)  # the API has started, and its port does not answer yet
        watchdog = _run(scripts / "run_modeler.sh", "--watchdog", env=env)  # leaves it to the start under way
        assert (watchdog.returncode, watchdog.stdout) == (0, ""), watchdog.stdout + watchdog.stderr
        said, _ = first.communicate(timeout=60)
        assert first.returncode == 0 and "starting API" in said, said
        _says(logs / "api.log", "event 9")
    [log] = _logs(logs)
    text = log.read_text(encoding="utf-8")
    assert "acme audit event 9 was not written" in text and text.count("uv run uvicorn") == 1  # before: two APIs


def test_a_start_while_the_last_api_still_ends_its_requests_starts_at_once_and_each_keeps_its_own_lines(tmp_path):
    """The API told to stop (a crash restart, a stop by hand that is not waited for) closes its port and ends a request
    in progress before it exits, logging meanwhile. The next start does not wait for it, and those last lines stay in
    the stopping API's own log, so QA finds them under the start of the API that wrote them."""
    with _server(tmp_path, SLOW_UV) as (scripts, logs, env):
        assert _run(scripts / "run_modeler.sh", env=env).returncode == 0
        os.kill(int((logs / "api.pid").read_text()), signal.SIGTERM)
        _closed(env)
        again = _run(scripts / "run_modeler.sh", env=env)
        assert again.returncode == 0 and "starting API" in again.stdout, again.stdout + again.stderr
        old, new = _logs(logs)
        _says(old, "event 10")
        _says(new, "event 9")
    assert "acme audit event 10 was not written" in old.read_text(encoding="utf-8").splitlines()[-1]  # after the start
    assert "event 10" not in new.read_text(encoding="utf-8")
    assert (logs / "api.log").resolve() == new.resolve()


def test_a_stop_waits_for_the_api_to_end_its_requests(tmp_path):
    """A stop (a deploy: stop_modeler.sh, then run_modeler.sh) while the API ends a request in progress, an audit write
    among them: the stop waits for the API to exit before it stops PostgreSQL, so that write is not failed by the stop."""
    with _server(tmp_path, SLOW_UV) as (scripts, logs, env):
        assert _run(scripts / "run_modeler.sh", env=env).returncode == 0
        stopped = _run(scripts / "stop_modeler.sh", env=env)
        assert "has not exited" not in stopped.stderr, stopped.stdout + stopped.stderr
        alive = subprocess.run(["pgrep", "-f", API.format(port=env["MODELER_API_PORT"])], capture_output=True, check=False)
        assert alive.returncode == 1  # before: the stop went on at once, the API still ending its request
    [log] = _logs(logs)
    assert "acme audit event 10 was not written" in log.read_text(encoding="utf-8").splitlines()[-1]


def test_each_line_of_the_apis_log_says_when_how_bad_and_from_where():
    code = ("import logging, sys, uvicorn.config\n"
            "uvicorn.config.Config('modeler_api.main:app', log_config=sys.argv[1])\n"  # as `uvicorn --log-config` does
            "logging.getLogger('uvicorn.error').info('Started server process')\n"
            "logging.getLogger('modeler_storage.part11').error('part11: acme audit event 2 was not written')\n"
            "logging.getLogger('httpx').info('HTTP Request: GET')\n")
    done = subprocess.run([sys.executable, "-c", code, str(ROOT / "deploy" / "server" / "api_logging.json")],
                          capture_output=True, text=True, timeout=60, check=True)
    assert all(re.match(rf"{TIME} (INFO|ERROR) ", line) for line in done.stderr.splitlines()), done.stderr
    assert re.search(rf"^{TIME} INFO uvicorn\.error: Started server process$", done.stderr, re.MULTILINE)
    assert re.search(rf"^{TIME} ERROR modeler_storage\.part11: part11: acme audit event 2 was not written$", done.stderr,
                     re.MULTILINE)  # before: the bare message, with no time (logging's last resort)
    assert "HTTP Request" not in done.stderr  # another library's INFO stays out, as before


def _command(tmp_path: Path, argv: list[str], stdin: str = "") -> tuple[subprocess.CompletedProcess[str], Path]:
    """A command run on the server with the API's settings, its Part 11 database refusing connections (stopped). What it
    said on the operator's terminal, and the server's logs."""
    env = {"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin", "MODELER_READ_ROOT": str(tmp_path / "read-root"),
           "MODELER_PART11_STORE": "postgres", "MODELER_LOGS": str(tmp_path / "logs"),
           "MODELER_DATABASE_URL": f"postgresql+asyncpg://modeler@127.0.0.1:{_free_port()}/modeler",
           "MODELER_MASTER_KEY": base64.b64encode(b"k" * 32).decode()}
    done = subprocess.run([sys.executable, *argv], env=env, cwd=tmp_path, input=stdin, capture_output=True, text=True,
                          timeout=120, check=False)
    return done, tmp_path / "logs"


def _kept(said: str, logs: Path, action: str) -> None:
    line = (rf"^{TIME} ERROR modeler_storage\.part11: part11: _platform audit event 1 was not written to the file chain "
            rf"\(action {action} on platform ")
    assert re.search(line, said, re.MULTILINE), said  # on the operator's terminal, timed (before: untimed)
    assert re.search(line, (logs / "commands.log").read_text(encoding="utf-8"), re.MULTILINE)  # before: kept nowhere


def test_the_settings_rewrite_keeps_a_failed_audit_writes_lines_where_qa_reads_them(tmp_path):
    from modeler_api import platform_settings as ps

    store = ps.AgentSettings(str(tmp_path / "read-root"))
    store.path.parent.mkdir(parents=True)
    legacy = {"provider": "anthropic", "model": "anthropic.claude-sonnet-5-5", "effort": "", "fallback": "", "by": "u",
              "at": "2026-11-27T10:00:00+00:00", "reason": "r"}
    store.path.write_text(json.dumps({"current": {"A6": legacy}, "history": [{"agent": "A6", "before": None, **legacy}]}))
    done, logs = _command(tmp_path, ["-m", "modeler_api.settings_rewrite", "--by", "ops:operator"])
    assert done.returncode == 1 and "no setting was rewritten" in done.stderr, done.stdout + done.stderr
    _kept(done.stderr, logs, "admin.agent.rewrite")


def test_keycloak_connect_keeps_a_failed_audit_writes_lines_where_qa_reads_them(tmp_path):
    code = ("import sys\n"
            "from modeler_api import keycloak_admin as kc, keycloak_connect\n"
            "class Nobody:\n    def people(self):\n        return []\n"
            "kc.test_key = lambda _s, _f: (True, 'Keycloak answers (a stand-in)')\n"  # Keycloak alone stands in
            "kc.directory_for = lambda _s, fields=None: Nobody()\n"
            "sys.exit(keycloak_connect.main(['--by', 'keycloak:admin via keycloak.sh connect']))\n")
    done, logs = _command(tmp_path, ["-c", code], stdin="a-stand-in-secret-0000")
    assert done.returncode == 1, done.stdout + done.stderr
    _kept(done.stderr, logs, "admin.key.add")
