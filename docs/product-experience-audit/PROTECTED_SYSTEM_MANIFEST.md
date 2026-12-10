# Protected system manifest and frontend allowlist (2026-12-10)

Recorded before any implementation. Discovery is read-only; no product file was changed to produce this audit.

## Starting state
- Checkout: branch `admin-console-refinement` at `5abaaefd` (7 commits ahead of `origin/main` `8fd964f6`, 5 behind).
  The admin refinement (tracker T62) is on this branch and not yet merged.
- Uncommitted at start: `docs/admin-transformation/VALIDATION_REPORT.md` (untracked; written by the earlier admin
  session; it still holds the placeholder `MAKE_TEST_RESULT` for `make test`). Left untouched.
- Integrity evidence: `git ls-files -s` of every tracked file outside `apps/web/{app,components,lib,e2e}` and `docs/`
  (1,446 entries; SHA-256 of the list `7553e2d4…1ff3`). Re-run the same command and compare after each milestone:
  `git ls-files -s | grep -v -E '\sapps/web/(app|components|lib|e2e)/' | grep -v -E '\sdocs/' | shasum -a 256`
  plus `git diff --stat <base>..HEAD -- . ':!apps/web/app' ':!apps/web/components' ':!apps/web/lib' ':!apps/web/e2e' ':!docs'`
  must be empty except `CHANGELOG.md` and `docs/plans/TRACKER.md` (the repo's own rules require both).
- Locked files: `docs/architecture/locked-files.json` (hashed; `tests/architecture/test_locked_files.py` fails on any
  change). None of them is in the allowlist below.

## During the audit
Another session switched this checkout to `main`, merged `origin/main` and T62 (now `e9563555`; row T63). The
fingerprint above therefore no longer matches `main`; take a fresh one from the base of any implementation branch.
This audit changed no tracked file (`git status`: only `docs/product-experience-audit/` untracked).

## Protected (read-only for this initiative)
Everything outside the allowlist, in particular: `services/**` (API, agents, orchestrator, engine worker),
`packages/**` (domain, CPF schema and builder, rulesets, acceptance, MAP, M15, audit chains, signatures), `deploy/**`,
`infra`/CI, `tests/**`, `docs/api/openapi.json`, `docs/architecture/locked-files.json`, `CLAUDE.md`.

Inside `apps/web`, by responsibility rather than folder:
| File | Why protected |
|---|---|
| `proxy.ts` | sign-in, token refresh, role gate (`/no-access`), API token injection |
| `app/auth/**/route.ts` | OIDC login, callback, logout route handlers |
| `lib/oidc.ts`, `lib/session.ts`, `lib/step-up.ts` | tokens, sessions, step-up for signatures (21 CFR Part 11) |
| `lib/api.ts` | server token and API base; error mapping (presentation wording may change only with care) |
| `lib/api-types.ts` | generated from `docs/api/openapi.json`; checked by `tests/architecture/test_openapi_contract.py` |
| `next.config.mjs`, `server.mjs`, `package.json`, `package-lock.json`, `tsconfig.json` | build, rewrites to the API, redirects, dependencies |
| `components/StepUpDialog.tsx` | the signature step-up flow (presentation may be restyled; its calls and order may not) |

## Frontend allowlist (after the owner approves a direction)
`apps/web/app/**/page.tsx`, `layout.tsx`, `loading.tsx`, `error.tsx`, `not-found.tsx`; `apps/web/app/styles/*.css`
(no token value changes in `tokens.css` without separate approval); `apps/web/components/**` (except the row above);
`apps/web/lib/*` presentation helpers (`words.ts`, `plain.ts`, `tableView.ts`, `tableSort.ts`, `freshness.ts`,
`admin-console.ts`, `portfolio.ts`, `reads.ts` read composition, not its endpoints); `apps/web/e2e/**` (tests);
`CHANGELOG.md` and `docs/plans/TRACKER.md` (required by the repo's own rules); `docs/product-experience-audit/**`.

Rules inside the allowlist: same endpoints, same request bodies, same reason/step-up/confirmation semantics; no new
dependency; redirects (in `next.config.mjs`) are not changed here — a route change that needs one is raised separately.

## Enforcement proposed (not applied: it changes Claude Code configuration, which needs the owner's word)
A project `PreToolUse` hook on `Edit|Write` that refuses any path outside the allowlist while the redesign runs, e.g.
a script reading the allowlist globs above. Existing hooks inspected: `.claude/settings.local.json` holds permissions
only; the repo's own guard is `tests/architecture/` (boundaries, locked-file hashes, OpenAPI contract) in `make test`.

## Test environment used for the audit
A local API (`MODELER_DEV_AUTH=1`, stub engine, a scratch `MODELER_READ_ROOT`) on 127.0.0.1:8021 and a copy of the
web app on 127.0.0.1:3021, with the e2e fixtures' made-up Exampleamide delivery. The servers already running on
:8000 and :3000 were not touched. Stub-engine numbers are software fixtures, never PBPK results.
