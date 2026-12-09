# Admin console: new feature proposals (none built; each needs the owner's approval)

Each is a capability the console does not have today, checked against the code (`admin_api.py`, `app/admin/**`).

## P1. An audit-trail viewer in the console — Pending User Approval
- Problem: every console look and change writes an audit event (`admin.view`, `admin.company.disable`, …) to the
  owner's or a company's chain, but the console cannot show them; the per-page "Changes" lists (Limits, Models, files
  permissions) cover only their own setting.
- Evidence it is missing: no `GET /api/v1/admin/audit*` route; no page reads the chains.
- Value: an administrator (or an inspector, 21 CFR Part 11) sees who changed what, when and why, in one place.
- Needs: a read-only, paged API over the audit chains (locked area: audit chains — the owner's approval and its own PR),
  a page under Operations, filters by company, action and date. Security: admin only; no secret ever in an event.
- Complexity: medium. Priority: high for regulator review.

## P2. Paging for usage runs beyond 500 — Pending User Approval
- Problem: `/admin/usage` lists at most 500 runs (`RUN_LIMIT`); older ones are counted but not listed.
- Evidence: `limit` clamped to 1..500 in `admin_api.py`; no cursor.
- Needs: a cursor (`before=<started_at>`) on GET usage, an "Older runs" link; OpenAPI change.
- Complexity: small. Priority: low until a deployment exceeds 500 runs in a period.

## P3. Server-side people search — Pending User Approval
- Problem: People filters by company in the browser over the whole realm; fine for a pilot, slow for hundreds.
- Evidence: `GET /admin/people` returns every person; the filter is client-side (`People.tsx`).
- Needs: `q` and paging on GET people (Keycloak's own search), a search field.
- Complexity: small. Priority: low now.

## P4. The Agents and models page made shorter — Pending User Approval (a design change of an existing page)
- Problem: 5,144 px and 82 buttons; with no key, each of 10 agents repeats "Add a key under Keys" six times; its
  agents table scrolls sideways at 1440 px.
- Not a new capability, but a redesign of a dense page that was out of this refinement's approved scope.
- Proposal: one banner when no key is active; each agent's choices collapsed behind its row; same actions.
- Complexity: medium (511-line component). Priority: medium.
