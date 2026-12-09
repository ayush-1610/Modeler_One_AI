# FS benchmark cases (proposed layout, FS-01; waiting for the owner's approval)

One folder per published case. The owner supplies papers and data; FS extracts each into a case record.

```
cases/
  <case-id>/                 e.g. C001-rifampicin-ddi (C + 3 digits + drug + theme)
    case.yaml                the case record (below)
    sources/                 the paper(s), supplements, data files exactly as supplied (never edited)
    data/                    observed profiles as extracted, one CSV per study arm, with page/figure/table refs
    answer/                  BLINDED: the published model choices and results; never given to the strategist
    criteria.yaml            pass criteria, frozen and hashed before any run (FS-01)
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
