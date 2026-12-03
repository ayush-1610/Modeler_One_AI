#!/usr/bin/env bash
# Shared configuration for the single-node Modeler One deployment, sourced by the other scripts.
# Everything here must work from a bare cron environment, so PATH and every tool location are explicit.

REPO="${MODELER_REPO:-$HOME/Modeler_One_AI}"
DATA="${MODELER_DATA:-$HOME/modeler-data}"
LOGS="${MODELER_LOGS:-$HOME/modeler-logs}"
STOPPED_FLAG="$DATA/.stopped"          # set by stop_modeler.sh so the watchdog does not resurrect it
API_PORT="${MODELER_API_PORT:-8000}"
WEB_PORT="${MODELER_WEB_PORT:-3000}"

mkdir -p "$DATA/read-root" "$DATA/objstore" "$LOGS"

# --- engine (conda R + PK-Sim + .NET), as installed by T-01 under ~/modeler-engine ---
export PATH="$HOME/.local/bin:$HOME/miniforge3/bin:$HOME/modeler-engine/dotnet:/usr/local/bin:/usr/bin:/bin"
export R_LIBS_USER="$HOME/modeler-engine/rlib"
export DOTNET_ROOT="$HOME/modeler-engine/dotnet"
export LC_ALL=en_US.UTF-8
export LD_LIBRARY_PATH="$R_LIBS_USER/ospsuite/lib:$HOME/miniforge3/lib:${LD_LIBRARY_PATH:-}"

# --- site settings and secrets, OUTSIDE the repository (read first: they decide the deployment below) ---
# ~/.modeler-secrets.env (chmod 600), with no spaces around "=": the agents' keys (below) and, once Keycloak runs, the
# lines `deploy/server/keycloak.sh env` prints. ~/.bashrc is not read by these scripts: cron and nohup start a
# non-interactive shell.
SECRETS_FILE="${MODELER_SECRETS_FILE:-$HOME/.modeler-secrets.env}"
[ -f "$SECRETS_FILE" ] && . "$SECRETS_FILE"

# --- sign-in and deployment ---
# With Keycloak configured (MODELER_OIDC_ISSUER in the secrets file): a production deployment, where every signature is
# a Part 11 signature (password + authenticator again, deploy/keycloak) and the API refuses the DEV verifier.
# Without it: a pilot (the owner's decision, 2026-10-09), held to production's engine settings but signing in with the
# DEV verifier, which is never Part 11. Both refuse to start unless the object store, the engine command and a real
# engine digest are set here (modeler_contracts.runtime).
if [ -n "${MODELER_OIDC_ISSUER:-}" ]; then
  export MODELER_DEPLOYMENT=production
  unset MODELER_DEV_AUTH
else
  export MODELER_DEPLOYMENT=pilot
  export MODELER_DEV_AUTH=1
fi
KEYCLOAK_HTTP_PORT="${MODELER_KEYCLOAK_HTTP_PORT:-8080}"
POSTGRES_PORT="${MODELER_POSTGRES_PORT:-5432}"
# PostgreSQL runs with the stack once it is installed here (deploy/server/postgres.sh).
postgres_installed() { [ -f "${MODELER_POSTGRES_HOME:-$HOME/modeler-postgres}/data/PG_VERSION" ]; }
# The web over HTTPS when a certificate is configured (keycloak.sh env prints it; apps/web/server.mjs serves it).
web_tls() { [ -n "${MODELER_WEB_TLS_PFX:-}${MODELER_WEB_TLS_CERT:-}" ]; }
web_scheme() { web_tls && echo https || echo http; }
# The address people open: MODELER_WEB_URL once sign-in goes through Keycloak (its certificate's name), else this
# server's first address.
web_address() { echo "${MODELER_WEB_URL:-$(web_scheme)://$(hostname -I 2>/dev/null | awk '{print $1}'):$WEB_PORT}"; }

# --- application: single-node local execution against the real engine ---
export MODELER_EXECUTION_BACKEND=local
export MODELER_READ_ROOT="$DATA/read-root"
export MODELER_OBJECT_STORE_URI="file://$DATA/objstore"
export MODELER_ENGINE_COMMAND="Rscript $REPO/services/engine-worker/r/run_job.R"
# The engine's identity. This server runs PK-Sim from its own installation (~/modeler-engine), not the published image,
# so it records the digest of the catalog harvested from that installation (golden/catalog.json; the canonical JSON
# hash the engine registration records as catalog_sha256), never the image's digest or the all-zero placeholder.
MODELER_ENGINE_CATALOG="$REPO/services/engine-worker/golden/catalog.json"
export MODELER_IMAGE_DIGEST="catalog:sha256:$(python3 -c 'import hashlib, json, sys; print(hashlib.sha256(json.dumps(json.load(open(sys.argv[1], encoding="utf-8")), sort_keys=True, separators=(",", ":")).encode()).hexdigest())' "$MODELER_ENGINE_CATALOG")"
export MODELER_API_BASE="http://127.0.0.1:$API_PORT"

# --- agents (decision D-16): the in-house model behind LiteLLM, and Ollama's web search. Their keys are in the secrets
# file read above, ~/.modeler-secrets.env:
#   export MODELER_LLM_PROVIDER=litellm           # unset or "disabled" = agents off, manual paths only
#   export LITELLM_BASE=http://127.0.0.1:4000/v1   # the LiteLLM proxy (this server)
#   export LITELLM_KEY=...                         # the proxy's master key
#   export MODELER_LLM_MODEL=qwen-coder            # the proxy's alias (default); not the Ollama tag
#   export MODELER_LLM_TIMEOUT_S=600               # a 30B model reading a long document needs minutes per turn
#   export OLLAMA_API_KEY=...                      # web search for the agents (optional; its own key)
# Check it before starting: source ~/.modeler-secrets.env && uv run python -m modeler_agents.llm_check --search

# node, for `next start`
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh" >/dev/null 2>&1

# True when something is listening on a port (bash's /dev/tcp needs no extra tooling).
port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") >/dev/null 2>&1; }
# True while an API process of this port is alive, answering or not: it ends the requests in progress before it exits
# (stop_modeler.sh waits for that).
api_running() { pgrep -f "uvicorn modeler_api.main:app --host 0.0.0.0 --port $API_PORT" >/dev/null; }

# The stack is healthy only when both halves answer, and Keycloak and PostgreSQL too once they are part of it.
keycloak_needed() { [ -n "${MODELER_OIDC_ISSUER:-}" ]; }
stack_healthy() {
  port_open "$API_PORT" && port_open "$WEB_PORT" && { ! keycloak_needed || port_open "$KEYCLOAK_HTTP_PORT"; } \
    && { ! postgres_installed || port_open "$POSTGRES_PORT"; }
}
