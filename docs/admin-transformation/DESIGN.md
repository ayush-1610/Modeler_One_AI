# Admin console refinement: design (approved by the owner, 2026-12-10)

## Intent
The platform owner's console (`/admin`) should read as one product: problems visible from the overview, each feature
in a predictable place, sensitive actions confirmed, no clipped tables. Everything it does today stays; its look stays
the product's (tokens, fonts, components); nothing outside the console changes; new capabilities are proposed, not
built (`NEW_FEATURE_PROPOSALS.md`).

## What discovery found (evidence: `BASELINE_AUDIT.md`)
The console is not the chaotic panel the brief hypothesised: 9 server-rendered pages, 28 endpoints all gated
server-side by `modeler-admin` (403 → the app's 404), 24 writes each with step-up + reason + audit event, 57 API
tests, pages 0.7–1.2 s, no console errors. The real defects are specific: a flat 9-link nav whose labels disagree with
page titles; an overview that hides what needs attention; a 2,300 px company page with an unconfirmed disable; tables
clipped at 1,440 px; five sensitive actions without confirmation; small layout inconsistencies.

## Goals / non-goals / anti-goals
- Goals: grouped nav; overview "Needs attention"; company page by responsibility; one readable usage table; confirmed
  sensitive actions; layout fixes.
- Non-goals: new endpoints, new data, route changes, theme or token changes, changes outside `/admin`, the Models
  page's internals (only its title).
- Anti-goals: any lost capability, any weakened check (role, step-up, reason, audit), the overview blocked by the
  engine check, an admin style leaking into product pages.

## Approaches considered
1. **Refine in place (chosen).** Keep routes and components; regroup the nav, add an attention list from existing
   reads, split the company page with URL tabs, a group-by switch on Usage, confirmation dialogs. Lowest risk, every
   deep link still works, all within `/admin`.
2. **Re-route into sections** (`/admin/identity/people`, `/admin/ai/keys`, …) with redirects. Clearer URLs, but every
   bookmark, test and Help link moves for a gain the grouped nav already gives. Rejected: cost without user value.
3. **Single-page console with client tabs.** Fewer pages, but it loses server rendering, deep links and the per-page
   audit "look" events. Rejected: breaks the established pattern.

## The design
- **Nav** (`components/shell/SideNav.tsx`, `AdminNav` only): four labelled groups. Overview · Companies and people
  (Companies, People) · AI agents (Agents and models, Keys, Limits, Usage and cost) · Operations (Intake pipeline,
  System status). Same routes. Page titles match nav labels ("Models" → "Agents and models").
- **Overview**: a "Needs attention" list from reads that exist (overview, keys, people readiness, system). Each item
  says what is wrong and links to the page that fixes it. The engine read (up to 20 s) streams in a Suspense
  boundary. "All clear" when nothing is found. The "last run" moment moves from figure size to a caption.
- **Company page**: tabs by URL (`?tab=overview|people|settings`). Overview: usage KPIs, projects, link to its runs.
  People: sign-in accounts, use per person, give projects. Settings: where its files may go, then a danger zone with
  disable/enable. The disabled banner stays above the tabs.
- **Usage**: the five groupings become one full-width table with a "Group by" switch (`?by=`, links, server-rendered).
  The company filter is a list of the companies. Company names link to their pages.
- **Confirmations** (kit `Dialog`) before: disable/enable a company, disable a person, reset an authenticator, a new
  password, retire a key. Each names the consequence. Server-side step-up, reason and audit are unchanged.
- **Fixes**: tables that fit (tokens in/out combined, as Companies already shows), the cost switch always in the page
  header, inline styles to classes, pipeline company panels link to the company.

## Calls left to the builder
Exact wording of attention items and dialogs (match the product's plain style); which tab a company link from
elsewhere opens (Overview); the danger-zone styling (existing `--err` tokens only).
