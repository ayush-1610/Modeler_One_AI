# Benchmark coverage matrix (case × scenario)

Coordinator, 2026-12-09. Assembled from `2026-12-mid3-shortlist.md` part (v) (FS-07), the tier-1 case folders
`cases/T1*/case.yaml` (FS-05), `2026-12-p2-p5-origin.md` (FS-08) and `2026-12-gap-search.md` part (v) (FS-09, rows C113–C124). Columns and meanings: `docs/plans/FS_FITTING_STRATEGIST.md`,
"Owner direction" (`hepatic` and `renal` = impairment; `IR/XR` = modified release or a formulation comparison). All tags
UNVERIFIED and name- or text-based; they are confirmed at extraction (FS-02) or conversion (FS-05).

Status: **A** = approved by the owner; **P** = proposed, awaiting approval; **c** = conditional; **w** = weak; **H** = held out
(suggested until the owner picks). Product test cases (generated data) are listed separately and never counted.

| Case | Status | Platform of the source | no-IV | IR/XR | particle-size/dissolution | food | DDI-inhibition | DDI-induction | PGx | renal | hepatic | paediatric | other-special-population | prodrug | metabolite | transporter | nonlinear | EHC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T101-digoxin-pgp | P (tier 1) | PK-Sim (OSP) | | | | | | | | | | | | | | ✓ | | |
| T102-clarithromycin-mbi | P (tier 1) | PK-Sim (OSP) | | | | | ✓ | | | | | | | | | | ✓ | |
| T103-raltegravir-formulation | A (tier 1), H | PK-Sim (OSP) | ✓ | ✓ | ✓ | ✓ | | | | | | | | | | | | |
| T104-dapagliflozin-ugt | P (tier 1) | PK-Sim (OSP) | | ✓ | ✓ | ✓ | | | | | | | | | ✓ | | | |
| T105-midazolam-cyp3a | P (tier 1) | PK-Sim (OSP) | | | | ✓ | | | | | | | ✓ | | ✓ | | | |
| C101-rivaroxaban-oral-base | A | PK-Sim 4.2 | | | ✓ | | | | | | | | | | | ✓ | ✓ | |
| C102-rivaroxaban-food-suspension | A, H | PK-Sim 4.2 | | | ✓ | ✓ | | | | | | | | | | | | |
| C103-allopurinol-metabolite | c | PK-Sim + MoBi | ✓ | | | | | | | | | | | | ✓ | | | |
| C104-paracetamol-metabolite | c | PK-Sim + MoBi | ✓ | | | | | | | | | | | | ✓ | | | |
| C105-quetiapine-ddi | A | Simcyp v11 | ✓ | | | | ✓ | ✓ | | | | | | | | | | |
| C106-quetiapine-ir-paediatric | A, H | Simcyp v11 | ✓ | | | | | | | | | ✓ | | | | | | |
| C107-quetiapine-xr | A | Simcyp v11 | ✓ | ✓ | | | | | | | | | | | | | | |
| C108-midodrine-prodrug | A, H | Berkeley-Madonna (lumped) | ✓ | | | | | | | | | | | ✓ | ✓ | | | |
| C109-mycophenolate-prodrug | A | Berkeley-Madonna (lumped) | ✓ | | | | | | | | | | | ✓ | ✓ | | | ✓ |
| C110-bambuterol-prodrug | A | Berkeley-Madonna (lumped) | | | | | | | | | | | | ✓ | ✓ | | | |
| ~~C111-diclofenac-pellet-fasted~~ | dropped | STELLA | ✓ | | ✓ | | | | | | | | | | | | | |
| ~~C112-diclofenac-pellet-food~~ | dropped | STELLA | ✓ | | ✓ | ✓ | | | | | | | | | | | | |
| C113-metformin-oct2-pgx | A (FS-09) | PK-Sim / MoBi 8.0 | | | | ✓ | | | ✓ | | | | | | | ✓ | ✓ | |
| C114-metformin-renal | A, H (FS-09) | PK-Sim 8.0 | | | | | | | | ✓ | | | | | | ✓ | | |
| C115-cabozantinib-ehc | A (FS-09) | PK-Sim 8 | ✓ | ✓ | | | | | | | | | | | | ✓ | | ✓ |
| C116-cabozantinib-hepatic | A, H (FS-09) | PK-Sim 8 | ✓ | | | | | | | | ✓ | | | | | | | |
| C117-cabozantinib-rifampin | A (FS-09) | PK-Sim 8 | ✓ | | | | | ✓ | | | | | | | | | | |
| C118-dextromethorphan-cyp2d6 | A (FS-09) | PK-Sim / MoBi 9.1 | | | | | | | ✓ | | | | | | ✓ | | | |
| C119-buprenorphine-iv-ddi | A (FS-09) | PK-Sim (8.0) | | | | | | ✓ | | | | | | | ✓ | ✓ | | |
| C120-buprenorphine-paediatric | A, H (FS-09) | PK-Sim (8.0) | | | | | | | | | | ✓ | | | | | | |
| C121-acetaminophen-pregnancy | A (FS-09) | PK-Sim / MoBi 7.2.0 | | | | | | | | | | | ✓ | | ✓ | | | |
| C122-atomoxetine-cyp2d6 | A (FS-09) | PK-Sim 7.1.0 | ✓ | | | | | | ✓ | | | | | | | | | |
| C123-propranolol-cirrhosis | A (FS-09) | PK-Sim | | | | | | | | | ✓ | | | | | | | |
| **Count (13 published, excl. c/w)** | | | 6 | 4 | 4 | 4 | 2 | 1 | **0** | **0** | **0** | 1 | 1 | 3 | 5 | 2 | 2 | 1 |
| **Count with FS-09 (24 published, excl. c/w)** | | | 10 | 5 | 4 | 4 | 2 | 3 | 3 | 1 | 2 | 2 | 2 | 3 | 8 | 6 | 3 | 2 |

Product test cases (generated data; scored separately, never evidence of fitting quality):
p2 dapagliflozin (no-IV, particle-size/dissolution, food); p3 midazolam (DDI-inhibition, metabolite); p4 voriconazole
(PGx, nonlinear); p5 digoxin (renal impairment, other-special-population).

## Gaps (published cases)
Before FS-09 (13 published cases, excl. c/w):
- **None:** PGx, renal impairment, hepatic impairment.
- **One:** DDI-induction (C105), paediatric with observed data (C106), EHC (C109, and the paper's model omits it),
  other-special-population (T105).
- **Two:** transporter, nonlinear, DDI-inhibition.
- Most tier-2 sources were built outside PK-Sim (Simcyp, Berkeley-Madonna, STELLA): their exposure results and
  mechanisms are comparable; their fitted parameter values are platform-specific and score as plausibility only.

After FS-09 (`2026-12-gap-search.md`): C113–C123 approved by the owner 2026-12-10 (hold-outs C114, C116, C120); C124
dropped. All UNVERIFIED until extraction (FS-02):
- **Filled:** PGx 3 (C113, C118, C122), hepatic 2 (C116, C123), DDI-induction 3 (+C117, C119), paediatric 2 (+C120),
  EHC 2 (+C115), other-special-population 2 (+C121, pregnancy).
- **Still thin:** renal impairment 1 (C114; C124 dropped); DDI-inhibition 2; particle-size/dissolution 4 and food
  4 unchanged.
- All FS-09 sources are PK-Sim models; four have OSP library models whose snapshots hold the fitted values (blinding,
  FS-03).

Update 2026-12-11: owner decisions applied (C105–C110 approved; C111/C112 dropped; T103 held out; C102 loses `IR/XR`). C113–C123 (FS-09, approved 2026-12-10) are in `2026-12-gap-search.md` and join this table when extracted. Counts above are from 2026-12-09.

Update 2026-12-11 (FS-02b, extraction of C113 / C114): C113 gains `food` (fed tablet studies, one training and seven test, with a fitted fed dissolution; FS proposal, the owner may revert); C114 unchanged. Record: `cases/C113-metformin-oct2-pgx/extraction/README.md`, open point 7.
