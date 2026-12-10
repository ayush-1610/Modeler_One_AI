# Product experience audit (2026-12-10): start here

The owner's master directive: understand the whole product read-only, audit every page and the admin console, propose
20–50 design directions within the existing theme, present them, and build nothing before the owner selects.

## Files
| File | Holds |
|---|---|
| `AUDIT_REPORT.md` | the findings and recommendations, sections A–J (assessment, unused backend data, inefficiencies, improvement register, admin, gallery, shortlist, roadmap, backend recommendations, decisions) |
| `DESIGN_CONCEPTS.md` | 40 directions with every field, scores, statuses and the hybrids (generated) |
| `gallery/index.html` | the visual gallery: open in a browser (standalone, made-up data) |
| `gallery/concepts.py` | the single source of the concepts; regenerates the two above |
| `PROTECTED_SYSTEM_MANIFEST.md` | protected files, the frontend allowlist, integrity baseline, enforcement proposal |
| `SKILL_EXECUTION_REGISTER.md` | which skills, subagents and tools actually ran, and why others did not |
| `findings/A–E` | the investigations' full reports (frontend map, API→UI, product and design heritage, admin, critique) |
| `findings/removal-DR.md`, `removal-ST.md`, `removal-IN.md` | the full inventories behind the removal list (`docs/plans/UX-03-removal-list.md`) |
| `H1_PLAN.md` | the H1 implementation plan (21 tasks), proposed; its room, Start and Inputs tasks wait for UX-03 |
| `screenshots/` | baseline at 1440 px, `baseline-metrics.json` (load ms, height, buttons, words per page) |
The brief suggested ~28 files; they are consolidated into these to match the repo's conventions (one report, one
catalogue, the evidence beside them).

## Decision log
- D-A1: built on the T62 admin refinement rather than repeating it. Another session merged it into `main` (`74fa252e`,
  row T63) while this audit ran in the same checkout; the merge changed one e2e line in `apps/web`, so the baseline holds.
- D-A2: the gallery is a local standalone HTML file, not a published artifact: the brief forbids sending internal
  product material to external services without the owner's word. Publishing it privately is the owner's call.
- D-A3: the baseline ran on an isolated copy (API :8021, web :3021, scratch data). The servers already on :8000/:3000
  were left alone; Next refused a second dev server in the same folder, hence the copy.
- D-A4: "core" vs "shortlist": correctness and clarity fixes that any direction needs are not offered as choices.

## Since the audit (2026-12-10)
- The owner approved H1 and the gated items R03, R04 and R08 (A08 not approved). UX-01 and UX-02 (PRs #239, #240) fixed
  the signing path and scoped a MAP's approval to its project.
- The owner set the coordination rules: UX numbering in `docs/plans/UX_TRACKER.md`, the Data room coordinator reviews
  anything on the room, Start or Inputs, and a removal list (UX-03) comes before any code there.

## Progress and handoff
- Done: discovery, baseline, findings, register, 40 concepts, gallery, critique, report. No product file changed
  (verify: `git status` shows only this folder untracked).
- Waiting on the owner: the selections in `AUDIT_REPORT.md` §J.
- Next exact action after selection: a written plan for the selected slices
  (superpowers:writing-plans), each slice inside the allowlist with its tests.
- Not done here: no screen-reader pass; no admin screenshots of my own (the T62 before/after in
  `docs/admin-transformation/screenshots/` were used); the Help page could not render in the isolated copy (it reads
  `docs/USING_THE_TOOL.md` two folders up), so its finding comes from the code.
