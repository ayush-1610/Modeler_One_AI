# Fitting patterns: inputs to the fitting-strategist workstream (FS)

Inputs only. Nothing here is a design decision; decisions are recorded in `docs/plans/FS_TRACKER.md` and
`docs/plans/FS_FITTING_STRATEGIST.md`.

| # | File | What it is | Added |
|---|---|---|---|
| 1 | `2026-12-09-owner-how-a-modeller-does-pi.md` | The owner's description of how a modeller does parameter identification in PK-Sim, what Modeler One should do, and the questions asked | 2026-12-09 |
| 2 | `2026-12-09-regulatory-grade-in-silico-modeling-handbook.pdf` | Handbook supplied by the owner: four-stage framework, the modeller's loop, defensible parameter search, back-and-forth calibration, evaluation, credibility vs decision risk, hypothesis / parameter / claim-to-evidence records. An independent educational synthesis, not an agency procedure; its numbers are illustrative. | 2026-12-09 |
| 4 | `incoming/batch-01/` | MID3 good-practice supplement (Marshall 2016, PMID 27069774): index of 103 case studies, no data; Part A input and tier-2 source list (see its README) | 2026-12-09 |
| 3 | `2026-12-09-current-fitting-as-built.md` | How S0–S7 fit today (engine, parameters, bounds, starts, optimizer, who chooses, what diagnosis reads and misses), from the code | 2026-12-09 |
| 5 | `2026-12-p2-p5-origin.md` | FS-08: data origin of validation projects p2–p5 (all generated, so product test cases), their objectives, inputs, dev/eval arms and scenario tags; verdicts await owner approval | 2026-12-09 |
| 6 | `2026-12-osp-scenarios.md` | FS-08: the 15 OSP library models tagged by the plan's scenario columns (name- and process-based), with tier-0 caveats | 2026-12-09 |
| 7 | `2026-12-mid3-shortlist.md` | FS-07 shortlist from the 103 MID3 entries (26 PBPK screened; batch 02 papers judged): C101–C112 proposed (C103–C104 conditional, C111–C112 weak), screening table, papers still to request; full texts in `incoming/batch-01/fulltext/`; UNVERIFIED | 2026-12-09 |
| 8 | `2026-12-gap-search.md` | FS-09 targeted search for the empty coverage columns: C113–C124 proposed from 8 open-access PK-Sim papers (C124 weak; hold-outs suggested C114, C116, C120), reserve list, papers to request; full texts in `incoming/batch-04/fulltext/`; UNVERIFIED | 2026-12-09 |

Other inputs named by the owner, read in place: `validation/walkthroughs/2026-12-09-project-1-server.md` (T19),
MS-01, `packages/pbpk-domain/src/pbpk_domain/rulesets/diag_rules.yaml`.

Coverage matrix (case × scenario, with gaps): `coverage.md` (coordinator, 2026-12-09).
