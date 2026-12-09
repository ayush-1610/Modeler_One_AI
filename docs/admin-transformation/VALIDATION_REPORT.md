# Admin console refinement: validation report (2026-12-10)

Branch `admin-console-refinement` from `origin/main` `aaa23a11`. Every result below was run in this session; where
something could not be checked it says so.

## Checks run
| Check | Command / method | Result |
|---|---|---|
| Admin e2e spec (production build, real API, real browser) | `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<Chrome> npx playwright test e2e/admin-console.spec.ts` | **5 passed**: non-admin gets the 404 at all 9 console addresses; the 4 pure tests (2 new) |
| Web typecheck (with the OpenAPI types check) | `npm --prefix apps/web run typecheck` | exit 0 (run after a fresh build) |
| Web build | `npm run build` (inside the e2e run) | succeeded |
| Python lint | `make lint` | `All checks passed!` |
| Python tests | `make test` | 4776 passed, 47 skipped, **12 failed, none from this change** (it changes no Python): 11 fail identically on unchanged `main` `aaa23a11` in a fresh worktree (`test_api_log` ×4, `test_keycloak_connect` ×4, `test_keycloak_theme_sync` ×2, `test_qualify_deploy` ×1: server scripts on this Mac); 1 (`test_validation_projects[01-metformin-vbe]`) fails only in this checkout because of git-ignored macOS `.DS_Store` files in `validation/` and passes in the fresh worktree |
| Architecture tests that read the web sources | `uv run pytest tests/architecture/test_web_client.py tests/architecture/test_openapi_contract.py` | 5 passed |
| Independent review | fresh reviewer (Opus) on the whole branch diff | 0 Critical, 3 Important (all fixed, see below), 6 Minor (1 fixed, 5 deferred) |

The browser e2e failed first with "Executable doesn't exist" for Playwright's headless shell (not installed on this
Mac; an environment gap, not the code). The cached Chromium 1194 is an incomplete install. The run above used the
installed Google Chrome through the config's own `PLAYWRIGHT_CHROMIUM_EXECUTABLE`.

## Browser verification (harness: real API, synthetic data, a test verifier holding `modeler-admin`)
| What | Evidence |
|---|---|
| Nav: four groups | headings Platform administration · Companies and people · AI agents · Operations |
| Overview "Needs attention" | items no master key, no AI key, agents off, fixture engine; each link lands on its page |
| Overview does not wait for the engine | engine started 6 s late: counters at 0.4 s with "Checking the engine…", the engine line at 6.7 s |
| Company tabs | Overview / People / Settings by `?tab=`; `?tab=bogus` → Overview; danger zone only on Settings |
| Company disable confirmed | Escape: 0 POST, reason kept, focus back on the button; confirm: the same `:disable` body as before (the API then refused it on this deployment, its existing behaviour without Keycloak, shown in the banner) |
| Key retire confirmed | cancel: 0 POST, reason kept; confirm: `:retire` with the same body; the key shows retired |
| Usage grouping | 5 groupings by `?by=`, `?by=weird` → agent; the costs switch keeps `by`; company links open the company |
| Usage company filter (review fix) | from `tenant_id=beta`, typing `acme` → 6 runs in one step; empty → 9 |
| Tables fit | no table scrolls sideways at 1440 px on Overview, Companies, Company (3 tabs), Usage, Limits, Pipeline, System; Company Overview scrolls 24 px at 1280 px |
| Phone (390 px) | no page-level sideways scroll on company and usage; overview 1 px (as in the baseline) |
| Console errors | none on any admin page |
| Not exercisable here | person disable / authenticator / password dialogs (no Keycloak on the harness: same component as company and key, which were exercised); pipeline company links (no pipeline runs) |

## Before / after (same harness, same data, 1440×900)
| Page | Load ms before → after | Height px before → after |
|---|---|---|
| Overview | 1224 → 940 | 941 → 1151 (adds the attention list) |
| Company | 1096 → 749 (Overview tab) | 2329 → 900 / 1195 / 900 by tab |
| Usage | 804 → 758 | 2560 → 1717 |
| Others | 708–839 → 713–948 | unchanged |
Load times are single warm-dev-server samples: no claim of a speed-up beyond "no regression"; the structural gains are
that the overview no longer depends on the engine check and the company page reads Keycloak only on its People tab.

## Review findings and what happened
- Important, fixed: "no AI key" shown while the agents run from the server's environment (test RED→GREEN); the usage
  company list collapsed to one company once filtered (typed field with suggestions); no CHANGELOG entry (added, with the
  session row and tracker T62). Minor, fixed: a stale code comment.
- Minor, deferred: attention order (an errored key test after a no-key warning; the engine line always last because it
  streams); `aria-live` on the whole attention list may re-announce on client navigation; focus falls to the page after
  a confirmed action (as the old buttons did); no admin browser fixture in the repo's e2e (the dev sign-in has no admin
  role); page eyebrows (not rendered by the kit `Hero`).

## Quality scorecard (0–10; design rows are judgement, engineering rows cite evidence)
| Dimension | Weight | Before | After | Evidence |
|---|---:|---:|---:|---|
| Functional correctness | 15 | 8 | 8 | everything worked before and after; preservation matrix fully found |
| Information architecture | 12 | 5 | 8 | grouped nav; company by responsibility; titles match nav |
| Navigation and discoverability | 10 | 5 | 8 | problems linked from the overview; companies linked from usage/pipeline; deep-linkable tabs |
| Visual design and consistency (judgement) | 10 | 6 | 7.5 | tables fit; switch placement; timestamp caption; same tokens |
| Workflow efficiency | 10 | 5 | 7.5 | what is wrong: 1 page instead of 3; usage −33 % height; company one tab at a time |
| Security and access control | 12 | 9 | 9 | server gating unchanged (e2e 404 test green); 5 actions now confirmed |
| Backend and API integration | 8 | 8 | 8 | no API change; one fewer Keycloak read on most company views |
| Performance | 7 | 7 | 8 | overview independent of the engine check (measured) |
| Reliability and error handling | 5 | 7 | 7.5 | engine read failure shown as "not checked" |
| Accessibility (partly verified) | 4 | 7 | 7 | kit dialog focus checked; no screen-reader pass; one deferred `aria-live` minor |
| Maintainability | 4 | 7 | 8 | page logic pure and tested; no inline styles |
| Responsive behaviour | 3 | 7 | 7 | no new overflow |
| **Weighted total** | 100 | **67** | **79** | |
The 90 target is not reached, and the score is not stretched to reach it: the Agents and models page (the densest)
was outside the approved scope (proposal P4), accessibility had no assistive-technology pass, and the repo has no admin
browser fixture. No release-critical gate failed: no capability lost, no security or authorization change, no API or
science change.

## Scope compliance
- Files changed: `apps/web/app/admin/**`, `apps/web/components/admin/**`, `apps/web/app/styles/admin.css`,
  `AdminNav` and one comment in `components/shell/SideNav.tsx`, new `apps/web/lib/admin-console.ts`,
  `apps/web/e2e/admin-console.spec.ts`, `CHANGELOG.md`, `docs/plans/TRACKER.md`, `docs/admin-transformation/**`
  (`git diff --stat aaa23a11..HEAD`).
- Not changed: any API, route, role, step-up, audit, OpenAPI, locked file, science code, global token or other page.
  The CSS added to the global `admin.css` uses classes used only under `/admin` (checked by the reviewer).
- Theme: the product's tokens, fonts and kit components only; no new dependency.
- No new capability built; four proposals wait in `NEW_FEATURE_PROPOSALS.md`.
- Non-admin pages: not regression-tested beyond the architecture tests and the shared shell's nav for non-admins (the
  e2e 404 test checks no console link appears); no file of theirs changed.
