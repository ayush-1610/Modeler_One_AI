#!/usr/bin/env bash
# Pre-flight for a local walkthrough: say what would stop the run, and the exact fix for each.
#
#   bash deploy/dev/preflight.sh
#
# Read-only: it changes nothing and never prints a secret (for a variable it says only whether it is set). Exits 0 when
# every check passes, 1 otherwise. Then run deploy/dev/local_setup.py (validation/GUIDE.md).
# Test seams: PREFLIGHT_ROOT (the checkout), PREFLIGHT_LLM_CHECK (the command that checks the API's model).
set -u

root="${PREFLIGHT_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
web="$root/apps/web"
image="${MODELER_ENGINE_IMAGE:-modeler-engine:ospsuite-12.4.4}"
fails=0

ok()   { printf 'ok    %s\n' "$1"; }
fail() { printf 'FAIL  %s\n      fix: %s\n' "$1" "$2"; fails=$((fails + 1)); }

# 1. node_modules matches the lock
if [ ! -d "$web/node_modules" ]; then
  fail "apps/web/node_modules is missing" "npm --prefix apps/web ci"
elif ! command -v npm >/dev/null 2>&1; then
  fail "npm is not installed" "install Node.js (the version in apps/web/package.json engines), then: npm --prefix apps/web ci"
elif ! (cd "$web" && npm ls --depth=0 >/dev/null 2>&1); then
  fail "apps/web/node_modules does not match package-lock.json (e.g. an older Next.js than the lock)" "npm --prefix apps/web ci"
else
  ok "node_modules matches the lock"
fi

# 2. a stale .next (older than the lock or package.json: its generated types fail the next build)
if [ -d "$web/.next" ] && { [ "$web/.next" -ot "$web/package-lock.json" ] || [ "$web/.next" -ot "$web/package.json" ]; }; then
  fail "apps/web/.next is older than the lock (stale generated types break 'next build')" "rm -rf apps/web/.next"
else
  ok "no stale apps/web/.next"
fi

# 3. the Playwright browser
if [ -n "${PLAYWRIGHT_CHROMIUM_EXECUTABLE:-}" ]; then
  if [ -x "$PLAYWRIGHT_CHROMIUM_EXECUTABLE" ]; then
    ok "PLAYWRIGHT_CHROMIUM_EXECUTABLE points at an executable"
  else
    fail "PLAYWRIGHT_CHROMIUM_EXECUTABLE is set but is not an executable file" "point it at a Chrome/Chromium binary, or unset it and run: npx --prefix apps/web playwright install chromium"
  fi
elif compgen -G "${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}/chromium-*" >/dev/null \
  || compgen -G "$HOME/Library/Caches/ms-playwright/chromium-*" >/dev/null; then
  ok "Playwright's chromium is installed"
else
  fail "no Playwright browser and PLAYWRIGHT_CHROMIUM_EXECUTABLE is not set" "npx --prefix apps/web playwright install chromium (or export PLAYWRIGHT_CHROMIUM_EXECUTABLE=<path to Chrome>)"
fi

# 4. Docker running and the engine image present
if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  fail "Docker is not running" "start Docker Desktop, then re-run this check"
elif ! docker image inspect "$image" >/dev/null 2>&1; then
  fail "the engine image $image is not built" "docker build --platform linux/amd64 -f services/engine-worker/Dockerfile -t $image ."
else
  ok "Docker is running and $image is present"
fi

# 5. the API's LLM is reachable
llm_check="${PREFLIGHT_LLM_CHECK:-uv run --directory $root python -m modeler_agents.llm_check}"
if $llm_check >/dev/null 2>&1; then
  ok "the agents' LLM answers (llm_check)"
else
  fail "the agents' LLM is not reachable (llm_check failed)" "export the keys the API runs with (e.g. source ~/.modeler-secrets.env), then run: uv run python -m modeler_agents.llm_check, and read why"
fi

# 6. the campaign wait
wait_min="${E2E_CAMPAIGN_WAIT_MIN:-}"
if [ -n "$wait_min" ] && awk -v v="$wait_min" 'BEGIN { exit !(v + 0 > 0) }'; then
  ok "E2E_CAMPAIGN_WAIT_MIN is set"
else
  fail "E2E_CAMPAIGN_WAIT_MIN is not set to a positive number (the e2e waits 8 min; a Docker campaign needs longer)" "export E2E_CAMPAIGN_WAIT_MIN=60"
fi

if [ "$fails" -eq 0 ]; then echo "preflight: all checks passed"; else echo "preflight: $fails check(s) failed"; fi
[ "$fails" -eq 0 ]
