# Modeler One — working rules

PBPK modelling platform on the OSP engine (PK-Sim). Goal: a regulator-reviewable model package (ICH M15, 21 CFR
Part 11), with simulations and parameter identification finishing within an hour on our servers.

## Start here, every session
1. `docs/plans/TRACKER.md` — the current focus, every open task and who has it, what waits on the owner, and the
   decisions all tasks rely on.
2. Given a task ID: its brief `docs/tasks/<ID>.md`, and work as `docs/tasks/README.md` says. Coordinating (planning,
   starting tasks, status): the skill `.claude/skills/coordinate/SKILL.md`.
3. Read further only what your task or brief names: sections of `docs/CONTINUATION_PACKAGE.md` (§4.1 is the S0–S7
   pipeline-coverage table) and of the plans in `docs/plans/`. **Search `CHANGELOG.md`, never read it whole** (about
   340,000 tokens). If you deviate from a plan, say so and record why.

## Record every change — not optional
- **Every commit that changes behaviour adds a `CHANGELOG.md` entry in the same commit**: what changed, why, and its
  impact. Science changes (model building, fitting, evaluation, acceptance, rulesets) always get an entry, however
  small. Entries go under `[Unreleased]`; the hash is added when that section is dated.
- **A stage changes status → update the coverage table in `docs/CONTINUATION_PACKAGE.md` §4.1 in the same commit.**
- **A task's status changes → update its row in `docs/plans/TRACKER.md` in the same merge.**
- **A new session or AI model takes over → add a row to the table at the end of `CHANGELOG.md`.**
- Before the context runs out, bring §4 of the continuation doc up to date.

## Scientific ground rules
- **Never invent PK-Sim names, paths or units.** Harvest them from the engine or the OSP reference snapshots
  (`services/engine-worker/golden/`). The builder has silently produced wrong models before: a raw `ValueOrigin`
  label made PK-Sim drop the simulation; an unbound process parameter left the model with no clearance.
- **A result counts only if it ran on real PK-Sim.** `deploy/dev/stub_engine.py` and `deploy/dev/analytical_engine.py`
  are software fixtures for tests — never present their numbers as simulation results or PBPK evidence.
- **SME-governed content** — `packages/pbpk-domain/src/pbpk_domain/rulesets/*.yaml`, acceptance criteria, MS-01 —
  changes only with the user's explicit approval, stays marked `UNVERIFIED`, and bumps the ruleset version.
- The CPF (Compound Parameter Framework) is the system of record; every simulation is regenerated from it.
- PK-Sim snapshots run only on **Linux** (macOS: unsupported / segfaults). Engine hosts: the server, or the Mac's
  Docker Desktop with the image from `services/engine-worker/Dockerfile`.

## Boundaries and locked files
- Layers and rules: `docs/ARCHITECTURE_BOUNDARIES.md`. Imports point down only (L0 `pbpk_domain` … L6 `modeler_api`,
  L7 web); routers do not import routers. `tests/architecture/` enforces this in `make test` and CI.
- **Locked files** — listed and hashed in `docs/architecture/locked-files.json` (approved 2026-10-07): the rulesets,
  requirement templates and MS-01 (SME-governed), the CPF schema and builder, harvested PK-Sim names and units,
  acceptance / MAP / split / diagnostics / M15 / reproducibility, both audit chains, signatures, auth, migrations, the
  engine scripts, golden files and image, CI, the boundary exceptions and this file. Change one only in its own PR
  with the owner's approval and a CHANGELOG entry, then refresh the hashes
  (`UPDATE_LOCKED=1 uv run pytest tests/architecture/test_locked_files.py`).
- Never loosen a guardrail to make a change pass: a new boundary exception needs the owner's approval; an API
  contract change updates `docs/api/openapi.json` and the CHANGELOG in the same commit.

## Branches — one integration branch
- **`main` is the single integration branch** (GitHub `ayush-1610/Modeler_One_AI`). Start every session or worktree
  from `origin/main`, merge your work back into `main` (fast-forward or merge commit, never a force-push), and push
  `main`. Long-lived side branches drift: on 2026-10-07 `main` was 85 commits behind the work and had to be merged.
- **Deploy only from `main`** (`bash deploy/dev/deploy_to_server.sh` from a checkout of `main`), so the server runs
  what GitHub `main` holds.
- A worktree's base must be `origin/main`, not the stale default; check `git log -1 origin/main` before branching.

## Engineering conventions
- `make test` (pytest), `make lint` (ruff, line 130, Python 3.12), `npm --prefix apps/web run typecheck` and `build`.
  Keep all of them green before committing.
- Tag tests with `@pytest.mark.req("T-xx")` for the trace matrix.
- Domain models are frozen pydantic. Match the surrounding code's style and comment density.
- Server: `ssh adt-server` (user `adt-ayush`, no sudo). `~/Modeler_One_AI` there is an **rsync target, not a git
  checkout** — deploy with `bash deploy/dev/deploy_to_server.sh`. Lifecycle scripts in `deploy/server/`.
- Engine on the Mac: `MODELER_ENGINE_COMMAND="bash $PWD/deploy/dev/docker_engine.sh"` (Docker Desktop running,
  image built from `services/engine-worker/Dockerfile`). Rebuild the image after changing `services/engine-worker/r/`.
- Security: `DevVerifier` / `MODELER_DEV_AUTH` is DEV ONLY. Never type, store or transmit the user's passwords;
  signatures come from the token's step-up, never a password in a request.
