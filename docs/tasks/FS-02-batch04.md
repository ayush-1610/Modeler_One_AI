# FS-02 batch 04: case extraction for C113–C123 (rows FS-02b, FS-02c, FS-02d, FS-02e)

Why: the owner approved C113–C123 on 2026-12-10, dropped C124 and held out C114, C116 and C120
(`docs/plans/FS_TRACKER.md`, "Decisions"). They fill the PGx, renal, hepatic, DDI-induction, paediatric, EHC and
pregnancy columns of `coverage.md`. This brief is `docs/tasks/FS-02.md` (batch 1) applied to these cases. Each row
below is one task chat; the chat does only its own cases.

| Row | Cases | Paper (PMID) | Full text and supplement |
|---|---|---|---|
| FS-02b | C113-metformin-oct2-pgx, C114-metformin-renal (held out) | 32449077 | `incoming/batch-04/fulltext/32449077/` |
| FS-02c | C115-cabozantinib-ehc, C116-cabozantinib-hepatic (held out), C117-cabozantinib-rifampin | 34067429 | `incoming/batch-04/fulltext/34067429/` |
| FS-02d | C118-dextromethorphan-cyp2d6, C119-buprenorphine-iv-ddi, C120-buprenorphine-paediatric (held out) | 35257505, 32585880 | `incoming/batch-04/fulltext/35257505/`, `.../32585880/` |
| FS-02e | C121-acetaminophen-pregnancy, C122-atomoxetine-cyp2d6, C123-propranolol-cirrhosis | 31347013, 30120390, 33762817 | `incoming/batch-04/fulltext/<PMID>/` |

Read: `CLAUDE.md`; `docs/tasks/README.md`; your row and "Decisions" in `docs/plans/FS_TRACKER.md` (FS tracker only;
never edit `docs/plans/TRACKER.md`); `docs/tasks/FS-02.md` (steps 1–6, Keep, Done when: follow them for your cases);
`docs/research/fitting-patterns/cases/README.md` and `validation/benchmark/` (schema, `validate_case.py`);
`docs/research/fitting-patterns/2026-12-gap-search.md` part (ii), your cases only; batch 1's worked example
`cases/C101-rivaroxaban-oral-base/` (layout, `extraction/README.md`, digitising scripts, overlays) and
`tests/validation/test_rivaroxaban_cases.py`; `packages/pbpk-domain/src/pbpk_domain/digitize.py`.

Differences from batch 1:
1. **Fitted values are marked in these papers.** Every value the paper or its supplement marks as optimised, fitted or
   estimated (e.g. "Optimized" in metformin ESM Table S2.3.1, footnote a in cabozantinib Table 1, "optim." in
   buprenorphine Table 2, footnote a in acetaminophen Table 1) goes to `answer/` only. Literature values next to them
   are inputs. Values "calculated by PK-Sim" are model choices (answer), not client inputs.
2. **Development vs evaluation per arm comes from the paper's own training / test labels** (ESM study tables; table
   references in `2026-12-gap-search.md` part ii). Record them; where the paper gives none (propranolol: "All the
   observed data sets were used for model evaluation"), propose roles and list them for the owner.
3. **Figure images.** The stored XML has no images. Fetch the article's figure images from Europe PMC
   (`https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/supplementaryFiles`, a zip with `*_Fig*_HTML.jpg` or
   `*-g00n.jpg`) into `sources/`, unedited, with the licence line. Supplement PDFs with vector plots (metformin,
   dextromethorphan, cabozantinib, buprenorphine ESMs) may be rendered to images for digitising; record the page and
   the render resolution. No other host; if images cannot be had, stop and ask.
4. **OSP library snapshots** (Metformin, Cabozantinib, Buprenorphine, Dextromethorphan on GitHub; metformin also in
   `services/engine-worker/golden/fixtures/`) hold the authors' observed data and fitted values. Digitise from the
   paper as in batch 1. You may read the snapshot's observed data **only to cross-check** one digitised arm per paper
   (report the agreement); never copy snapshot data into `data/`, and never copy a snapshot or its fitted values
   outside `answer/`. Whether snapshot data may replace digitising is an owner question: list it in your report.
5. **Scope per arm.** Extract the arms that the case uses (gap-search part ii, "Proposed split" and tags). Arms that
   are many and similar (e.g. metformin's 39 healthy studies) may be digitised for the arms the paper shows in the
   main-text figures first; list the rest as "not digitised in this batch" with their ESM location. Do not stop
   because an arm is missing; never reconstruct a profile from text or summary statistics.
6. **Hold-outs:** `split: evaluation` for C114, C116, C120; `split: development` for the others.
7. **Shared perpetrator models:** C117 and C119 use the published rifampicin model (Hanke 2018; OSP library
   `golden/fixtures/Rifampicin-Model.json`). Record it as a referenced model, not an input you extract.

Keep: FS-01 field names; scenario columns and owner meanings (`hepatic` / `renal` = impairment; `IR/XR` = modified
release or formulation comparison); tags as in `coverage.md` unless the extraction shows otherwise (say so); no blinded
value outside `answer/`; everything UNVERIFIED.

Done when: every case of your row validates with `validate_case.py` (unfrozen reported, not a failure); every input
and data file cites page / table / figure; every digitised CSV carries its calibration and "digitised, UNVERIFIED";
a test `tests/validation/test_<drug>_cases.py` checks that your cases validate and that no `answer/` value appears in
`case.yaml` or `data/`; `make test` and `make lint` green. Tracker row (yours only), CHANGELOG entry (new benchmark
content), coverage tags corrected if the extraction changes them.

Out of scope: building projects (FS-03), freezing criteria, cases other than your row's, any product package, locked
or SME-governed files, `docs/plans/TRACKER.md`, environment changes.

Owner approval needed for: evidence roles where the paper gives none, each case's criteria before freezing, the OSP
snapshot question (difference 4).

Model / risk: Opus / science (`/code-review` once, high effort). Branch `fs/02-<row letter>-<drug>` (e.g.
`fs/02b-metformin`), merged into `main` (rebase on `origin/main` first; other FS-02 rows merge in parallel, so expect
conflicts only in `FS_TRACKER.md`, `coverage.md` and `CHANGELOG.md`, and keep both sides).
