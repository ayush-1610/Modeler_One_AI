# FS benchmark cases (layout and schema, FS-01)

One folder per published case. The owner supplies papers and data; FS extracts each into a case record.

```
cases/
  <case-id>/                 e.g. C001-rifampicin-ddi (C + 3 digits + drug + theme)
    case.yaml                the case record (below)
    sources/                 the paper(s), supplements, data files exactly as supplied (never edited)
    data/                    observed profiles as extracted, one CSV per study arm, with page/figure/table refs
    answer/                  BLINDED: the published model choices and results; never given to the strategist
    criteria.yaml            pass criteria, frozen and hashed before any run
    criteria.lock            written by --freeze: sha256 of criteria.yaml, UTC time, who
```

## The case record (case.yaml)
| Field | Content |
|---|---|
| id, title, citation | case id; paper title; DOI / PMID; supplement refs |
| question | the paper's question of interest and its context of use, as the paper states it |
| drug(s) and modality | compound(s), roles (victim, perpetrator, metabolite), small molecule / other |
| hard-case tags | e.g. no-IV, nonlinear, transporter, EHC, food, formulation, DDI, metabolite, special population, pediatric |
| studies | per study: design, dose and regimen, route, formulation, food, population and demographics, sampling, assay / LLOQ, mean or individual, SD |
| data | which arms have observed profiles, where from (figure / table / supplement / digitized), units as reported |
| evidence roles | which studies the paper used for development and which for evaluation |
| model inputs given | physicochemical and in vitro inputs the paper reports as inputs (not fitted) |
| answer (blinded, `answer/`) | published model choices (platform and version, partition and permeability methods, enzymes and transporters with kinetics, fitted parameters with values and bounds if given) and published results (fitted values, predicted / observed ratios, figures) |
| extraction | who extracted, each value's page / figure, status UNVERIFIED until the owner or SME confirms |

## Pass criteria (criteria.yaml), set per case before any run
- **Exposure:** per study arm, predicted/observed AUC and Cmax within the case's limits (e.g. the paper's own
  acceptance, or 1.25-fold / 2-fold as the case sets), plus profile-level GMFE.
- **Mechanism:** the strategist reaches the paper's mechanism, or a defensible alternative stated with evidence
  (e.g. "OATP1B fitted, not hepatic CL alone"). Matching numbers with the wrong mechanism is a fail.
- **Plausibility:** fitted values inside physiological / measured ranges; no bound hits left unexplained.
- **Evaluation:** the paper's evaluation studies are predicted, not fitted.
- **Record:** every decision has its hypothesis / parameter-decision record (handbook p. 24).
Criteria are frozen (hash in the case folder) before the first run; changing them needs the owner's approval and a
note, so criteria are never tuned to results.

## Final fields (FS-01; code: `validation/benchmark/case_schema.py`)
`case.yaml` adds to the table above: `split: development | evaluation` (hold-out), `tier: 1 | 2`, and
`extraction: {extracted_by, extracted_on, status}` where `status` is `UNVERIFIED` or `CONFIRMED` (then `confirmed_by`
and `confirmed_on` are required). Every extracted value (`question`, each `studies[]`, `data[]` file, `model_inputs[]`)
carries `ref: {source?, page | figure | table | supplement}`; at least one location is required. Owner direction adds `origin: published | generated` (generated = product test case, scored separately), `objective` and
`why_pbpk` (`{text, ref}` as the source states them; `text: not stated` needs no ref) and `scenarios` (only the 16 scenario
columns of `FS_FITTING_STRATEGIST.md` "Owner direction"; any other tag fails). Top-level keys: `id`
(`C001-drug-theme`, equals the folder name), `split`, `tier`, `origin`, `objective`, `why_pbpk`, `scenarios`, `citation`, `question`, `drugs`, `hard_case_tags`,
`studies`, `data`, `evidence_roles {development, evaluation, not_determinable}`, `model_inputs`, `extraction`, `criteria_changes`.

**Tier 1 (FS-05).** An OSP library model as a re-fit case: id `O1nn-drug-theme` (an O-id must be `tier: 1`), built by
`validation/benchmark/osp_to_case.py` from a golden snapshot (copied unedited into `sources/`). `citation.url` names the
model repository when there is no DOI / PMID; `evidence_roles.not_determinable` holds studies whose fitting / evaluation
role the snapshot does not state. `answer/fitted_parameters.yaml` holds only values the snapshot marks as fitted. The
five cases and their open points: `../2026-12-osp-tier1-cases.md`.
`data[].file` names a CSV in `data/`; every CSV there must be named, and vice versa.

`criteria.yaml`: `case_id`, `exposure[]` (per study: `auc_ratio`, `cmax_ratio` as `[low, high]`, and a GMFE criterion:
`gmfe_max`, or `pe_limit_pct` for the owner's acceptance rule of 2026-12-11: |PE| < 10 % for AUC and Cmax, strict,
with the ratio bounds set to its edges),
`mechanism[]` (`statement`, `defensible_alternatives`), `plausibility` (`ranges`, `unexplained_bound_hits_allowed`),
`evaluation_predicted_not_fitted`, `decision_record_required`. `answer/` holds free text and numbers with units as
published; `case.yaml` and `data/` never reference it (the validator fails on any `answer/` path).

## Validator and freezing
```
uv run python validation/benchmark/validate_case.py <case-dir>            # exit 0 / 1, one line per problem
uv run python validation/benchmark/validate_case.py --freeze <case-dir>   # writes criteria.lock
```
It checks the folder layout, both schemas, `data/*.csv` against `case.yaml`, blinding, and the lock. Without a lock it
prints `NOT FROZEN` (exit 0); FS-04 refuses unfrozen cases. After freezing, a `criteria.yaml` whose sha256 differs from
the lock fails, unless `case.yaml` has a `criteria_changes` entry `{new_sha256, approved_by, approved_on, reason}`
matching the new hash; then re-run `--freeze` to record it. Tests use the placeholder fixture under
`tests/validation/fixtures/benchmark_case/` (not a case).
