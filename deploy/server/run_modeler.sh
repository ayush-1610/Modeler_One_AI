#!/usr/bin/env bash
# Start the whole Modeler One tool on this server: API + web + engine, reachable at one URL.
# Idempotent: if the stack is already answering it does nothing, so it is safe from cron and by hand.
#
#   run_modeler.sh              a human start — overrides an earlier deliberate stop
#   run_modeler.sh --watchdog   an automatic start (cron) — leaves a deliberate stop alone
set -euo pipefail
. "$(dirname "$(readlink -f "$0")")/_env.sh"

AUTOMATIC=0
[ "${1:-}" = "--watchdog" ] && AUTOMATIC=1

# One start at a time (the @reboot line, the watchdog, a deploy and a start by hand all run this): a second one while the
# API is still starting (its Part 11 check can take up to 30 s on a slow database) would start another API, which could
# not bind its port, and point api.log at that one's log. A watchdog run leaves it to the one under way; a start by hand
# waits for it. Nothing started here keeps the lock (9>&-).
exec 9>"$LOGS/run_modeler.lock"
if [ "$AUTOMATIC" = 1 ]; then flock -n 9 || exit 0; else flock 9; fi

if stack_healthy; then
  [ "$AUTOMATIC" = 1 ] || echo "already running: $(web_address)"
  exit 0
fi

# An automatic start must respect a deliberate stop, or stop_modeler.sh would be undone within minutes.
if [ "$AUTOMATIC" = 1 ] && [ -f "$STOPPED_FLAG" ]; then
  exit 0
fi
# A human start clears the flag; the stack is expected up from now on.
rm -f "$STOPPED_FLAG"

# No demo project is seeded here: a user starts projects from the wizard (a published model's real data, or the
# clearly labelled illustrative quick check), so nothing in the tool is pre-made and unexplained. The worked examples
# are loaded on request, through the API like a user, by deploy/server/seed_examples.sh.

cd "$REPO"

# PostgreSQL first once it is installed (Keycloak's database, the platform's records), then Keycloak when sign-in goes
# through it: the web sends people there and the API reads its keys.
if postgres_installed && ! port_open "$POSTGRES_PORT"; then
  bash "$REPO/deploy/server/postgres.sh" start 9>&- || echo "PostgreSQL did not start; see $LOGS/postgres.log" >&2
fi
if keycloak_needed && ! port_open "$KEYCLOAK_HTTP_PORT"; then
  bash "$REPO/deploy/server/keycloak.sh" start 9>&- || echo "Keycloak did not start; see $LOGS/keycloak.log" >&2
fi

if ! port_open "$API_PORT"; then
  echo "starting API on :$API_PORT"
  # Each start of the API writes a log of its own, named by when it started, and api.log points to the newest. Nothing
  # is renamed or emptied, so every line stays in the log of the API that wrote it, also the last lines of one still
  # ending its requests after a stop. QA reads them for a failed Part 11 audit write
  # (docs/runbooks/part11-audit-mirror.md §2). Each line begins with its time, level and logger (api_logging.json).
  if [ -f "$LOGS/api.log" ] && [ ! -L "$LOGS/api.log" ]; then  # the one log of the starts before this rule
    mv "$LOGS/api.log" "$LOGS/api.$(date -u -r "$LOGS/api.log" +%Y%m%dT%H%M%SZ)-earlier.log"
  fi
  api_log="api.$(date -u +%Y%m%dT%H%M%S.%3NZ).log"  # one start at a time (above): never one name twice
  nohup uv run uvicorn modeler_api.main:app --host 0.0.0.0 --port "$API_PORT" \
      --log-config "$REPO/deploy/server/api_logging.json" >> "$LOGS/$api_log" 2>&1 9>&- &
  echo $! > "$LOGS/api.pid"
  ln -sfn "$api_log" "$LOGS/api.log"
fi

if ! port_open "$WEB_PORT"; then
  if web_tls; then
    # HTTPS (production with Keycloak): Next's handler behind node:https, with the configured certificate
    echo "starting web on :$WEB_PORT (HTTPS)"
    MODELER_WEB_PORT="$WEB_PORT" nohup node "$REPO/apps/web/server.mjs" > "$LOGS/web.log" 2>&1 9>&- &
  else
    echo "starting web on :$WEB_PORT"
    nohup npm --prefix "$REPO/apps/web" start -- -H 0.0.0.0 -p "$WEB_PORT" \
        > "$LOGS/web.log" 2>&1 9>&- &
  fi
  echo $! > "$LOGS/web.pid"
fi

# Give both a moment, then report honestly rather than assuming success.
for _ in $(seq 1 30); do
  sleep 1
  stack_healthy && break
done

if stack_healthy; then
  echo "up: $(web_address) ($MODELER_DEPLOYMENT)"
else
  echo "NOT fully up — check $LOGS/api.log and $LOGS/web.log" >&2
  port_open "$API_PORT" || echo "  API (:$API_PORT) is not answering" >&2
  port_open "$WEB_PORT" || echo "  web (:$WEB_PORT) is not answering" >&2
  keycloak_needed && ! port_open "$KEYCLOAK_HTTP_PORT" && echo "  Keycloak (:$KEYCLOAK_HTTP_PORT) is not answering" >&2
  postgres_installed && ! port_open "$POSTGRES_PORT" && echo "  PostgreSQL (:$POSTGRES_PORT) is not answering" >&2
  exit 1
fi
