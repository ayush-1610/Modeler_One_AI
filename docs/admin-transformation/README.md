# Admin console refinement (2026-12-10): start here

The platform owner's console (`/admin`) refined as one product, at the owner's request. Scope: the console only; no
API, route, role, step-up, audit or theme change. Tracker row T62.

| Document | What it holds |
|---|---|
| `DESIGN.md` | the approved design: intent, approaches considered, what was built and why |
| `PLAN.md` | the implementation plan, task by task |
| `BASELINE_AUDIT.md` | how the baseline was taken, measurements, the brief's hypotheses checked, the feature inventory and preservation matrix |
| `VALIDATION_REPORT.md` | tests and checks run with their results, the review, before/after metrics, scorecard, scope compliance |
| `NEW_FEATURE_PROPOSALS.md` | capabilities found missing, not built, each pending the owner's approval |
| `screenshots/` | before/after at 1440 px on the same synthetic data |

## How to see the console locally
The development sign-in holds no `modeler-admin`, so `/admin` shows the app's 404 with it (by design). To look at the
console on a laptop, run the API with a test verifier that holds the role, as `services/api/tests/test_admin_api.py`
does (`app.dependency_overrides[get_verifier]`), against a throwaway `MODELER_READ_ROOT`, then `npm --prefix apps/web
run dev`. Never against a live deployment's data.

## Adding to the console later
- Put a new page in the nav group that owns its responsibility (`AdminNav` in `components/shell/SideNav.tsx`): Companies
  and people, AI agents, or Operations. A fourth top-level item needs a reason.
- A page with views takes them from the address (`LinkTabs` in `components/admin/AdminParts.tsx`, parsing in
  `lib/admin-console.ts` with a safe default), so every view can be linked to and stays server-rendered.
- Anything the overview should flag goes in `attentionItems` / `engineAttention` (`lib/admin-console.ts`) with a test
  in `e2e/admin-console.spec.ts`, built from reads the overview already makes; a slow read goes behind its own Suspense.
- An action that changes who can sign in, or what a key opens, uses `ConfirmAction` (`components/admin/Confirm.tsx`)
  and keeps the API's reason and step-up.
- Usage tables use `.admin-table`; colours only from `tokens.css`.

## Handoff
State: built on branch `admin-console-refinement`, verified (see `VALIDATION_REPORT.md`); merge to `main` waits for
the owner. Open: the proposals in `NEW_FEATURE_PROPOSALS.md`.
