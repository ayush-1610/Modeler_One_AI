#!/usr/bin/env bash
# Stop the tool and mark it intentionally stopped, so the watchdog leaves it alone until the next start.
set -uo pipefail
. "$(dirname "$(readlink -f "$0")")/_env.sh"

touch "$STOPPED_FLAG"

for name in api web; do
  pidfile="$LOGS/$name.pid"
  if [ -f "$pidfile" ] && kill "$(cat "$pidfile")" 2>/dev/null; then
    echo "stopped $name (pid $(cat "$pidfile"))"
  else
    echo "$name not running from a pid file"
  fi
  rm -f "$pidfile"
done

# Catch anything started outside the pid files (e.g. a manual run).
pkill -f "uvicorn modeler_api.main:app --host 0.0.0.0 --port $API_PORT" 2>/dev/null || true
pkill -f "next-server" 2>/dev/null || true
pkill -f "apps/web/server.mjs" 2>/dev/null || true
# The API ends the requests in progress before it exits, an audit write among them (up to 40 s, the runbook's §3.1):
# wait for it, 60 s at most, before PostgreSQL stops below, so such a write is not failed by the stop itself.
for _ in $(seq 1 60); do api_running || break; sleep 1; done
api_running && echo "the API has not exited after 60 s; PostgreSQL is stopped all the same" >&2
# Keycloak, when it was started with the stack
[ -f "$LOGS/keycloak.pid" ] && bash "$REPO/deploy/server/keycloak.sh" stop
# PostgreSQL last, once nothing uses it
postgres_installed && bash "$REPO/deploy/server/postgres.sh" stop
echo "stopped (marked as intentionally down)"
