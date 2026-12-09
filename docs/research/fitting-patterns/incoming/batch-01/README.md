# Batch 01 (owner, 2026-12-09)

Files exactly as supplied (renamed only to drop the upload prefix; content unchanged).

| File | sha256 | What it is |
|---|---|---|
| `PSP4-5-093-s001.pdf` | `a6308929d2fdfbf9aba42a4a5ba2d9868461047b629e3930020b8c6237e85f44` | Supplement 1 (PDF, 36 pp.) |
| `PSP4-5-093-s002.xlsx` | `ae9122c3a2af0365222f1cf6c6a39f14589e824bbeda2d249565248b5a25e9b1` | Supplement 2 (sheets "Overview and Introduction", "Application Examples") |

Source: Marshall SF et al. (EFPIA MID3 Workgroup), "Good Practices in Model-Informed Drug Discovery and Development:
Practice, Application, and Documentation", CPT Pharmacometrics Syst Pharmacol 2016;5(3):93–122,
doi:10.1002/psp4.12049, PMID 27069774, PMC4809625. Licence CC BY-NC-ND 4.0 (PubMed Central): stored unedited.

## What FS found (coordinator, 2026-12-09)
Both files are the same **index of 103 literature case studies** of MID3 (key question, application type, phase,
modelling approach, EMA / EFPIA impact level, PMID). They hold no observed concentration data and no model, so they
are **not a benchmark case themselves** (no `cases/<id>/` from this batch).

Uses:
1. **Part A input:** the MID3 framing of a key question, its impact level (EMA / EFPIA) and the documentation
   expected; read with the handbook and ICH M15 for "how Modeler One asks for and uses the context of use".
2. **Source list for tier-2 candidates:** 26 entries are "Systems Pharmacology and PBPK"; 10 of those have key theme
   PK. The PBPK-PK entries (sheet row number: topic, PMID) are 12 (Simcyp IVIVE, 4 discovery compounds, 22228214),
   13 (PhRMA CPCDC blinded PBPK profiles, 21541937), 33 (OrBiTo review, 24060672), 35 (oral prodrugs: mycophenolate
   mofetil, midodrine, bambuterol, 23280406), 36 (cilostazol particle size, dogs, 20554023), 37 (weakly basic
   compound A, achlorhydria, 21981752), 42 (codeine / morphine / M6G pharmacogenomics, 22352453), 46 (diclofenac
   pellets, STELLA, 24462791), 92 (rivaroxaban paediatric, 23912563), 102 (quetiapine IR / XR paediatric,
   24797229). Which become cases is the owner's choice; the full texts and data are needed for each.
