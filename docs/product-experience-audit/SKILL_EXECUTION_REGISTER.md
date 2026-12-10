# Skill and capability execution register

Only what actually ran is listed as run. "Not used" says why.

## Capabilities found in this environment (2026-12-10)
- Skills: Superpowers (brainstorming, writing-plans, TDD, systematic-debugging, verification-before-completion,
  subagent-driven-development, requesting-code-review), planning-with-files, frontend-design, impeccable, hallmark,
  taste-skill, design:* (design-critique, accessibility-review, ux-copy, design-system, user-research),
  product-management:*, engineering:* (architecture, code-review, testing-strategy), dataviz, unslop, emil:*, the
  project's own `coordinate` skill.
- Subagents: general-purpose, Explore, Plan, feature-dev (code-explorer, code-architect, code-reviewer),
  pr-review-toolkit (code-reviewer, silent-failure-hunter, type-design-analyzer), impeccable reviewers.
- Browser: Playwright (Node library with the installed Chrome), the app's built-in browser pane, Claude in Chrome.
- Connectors needing sign-in (not used): Figma, Notion, Linear, Slack, GitHub (plugin), Amplitude and others.
  None was needed: no external design service received any product material.
- Claude Artifacts: a Design type exists; not used for publishing (see the decision log, D-A2).

## Register
| # | Phase | Primary capability | Supporting | Status | Evidence / output |
|---|---|---|---|---|---|
| 1 | 0 History | project docs + git (direct) | — | run | prior admin audit in `docs/admin-transformation/` read; T62 branch state recorded |
| 2 | 2 Architecture / frontend map | general-purpose subagent "A" (read-only) | — | run | `findings/A_frontend_map.md` |
| 3 | 3 API→UI | general-purpose subagent "B" (read-only) | — | run | `findings/B_api_ui.md` |
| 4 | 1 Product + 7 heritage | general-purpose subagent "C" (read-only) | — | run | `findings/C_product_design.md` |
| 5 | 6 Admin | general-purpose subagent "D" (read-only) | — | run | `findings/D_admin.md`; 4 claims spot-checked by the orchestrator (all held) |
| 6 | 4 UX baseline | Playwright + Chrome on an isolated local copy | design:design-critique (framework applied) | run | `AUDIT_REPORT.md` §C, `screenshots/` + `baseline-metrics.json` |
| 7 | 4 Accessibility | Playwright keyboard pass, 390 px overflow check, token contrast from `tokens.css` comments | — (design:accessibility-review not loaded: a full WCAG pass belongs to implementation) | partial | keyboard focus checked on Home; no screen-reader pass |
| 8 | 9–10 Concepts and gallery | frontend-design (loaded; plan reviewed against the brief: the product's own tokens) | impeccable design hook ran on every write (heading-order finding fixed; font finding = the product's brand font, narrow ignore recorded) | run | `gallery/index.html` |
| 9 | 11 Critique | independent general-purpose subagent "E" given the evidence, not the conclusions | design:design-critique framework | run | `findings/E_critique.md`; 6 of its claims checked (4 held, 2 wrong); C06 removed, C34–C40 added, hybrids revised |
| 10 | 14+ Implementation | not started: waits for the owner's selection | superpowers:writing-plans, TDD, verification | pending | — |

## Not used, and why
- planning-with-files: its files (`task_plan.md` etc. at the repo root) would clash with the repo's own conventions
  (`docs/plans/TRACKER.md`); this folder's `README.md` (progress, decision log, handoff) plays the same role.
- superpowers:brainstorming: built for a one-question-at-a-time dialogue; the brief asked for questions only where the
  repo cannot answer, so the brainstorm ran as concept generation + critique instead.
