# Benchmark coverage matrix (case × scenario)

Coordinator, 2026-12-09. Assembled from `2026-12-mid3-shortlist.md` part (v) (FS-07), the tier-1 case folders
`cases/T1*/case.yaml` (FS-05) and `2026-12-p2-p5-origin.md` (FS-08). Columns and meanings: `docs/plans/FS_FITTING_STRATEGIST.md`,
"Owner direction" (`hepatic` and `renal` = impairment; `IR/XR` = modified release or a formulation comparison). All tags
UNVERIFIED and name- or text-based; they are confirmed at extraction (FS-02) or conversion (FS-05).

Status: **A** = approved by the owner; **P** = proposed, awaiting approval; **c** = conditional; **w** = weak; **H** = held out
(suggested until the owner picks). Product test cases (generated data) are listed separately and never counted.

| Case | Status | Platform of the source | no-IV | IR/XR | particle-size/dissolution | food | DDI-inhibition | DDI-induction | PGx | renal | hepatic | paediatric | other-special-population | prodrug | metabolite | transporter | nonlinear | EHC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T101-digoxin-pgp | P (tier 1) | PK-Sim (OSP) | | | | | | | | | | | | | | ✓ | | |
| T102-clarithromycin-mbi | P (tier 1) | PK-Sim (OSP) | | | | | ✓ | | | | | | | | | | ✓ | |
| T103-raltegravir-formulation | P (tier 1), H? | PK-Sim (OSP) | ✓ | ✓ | ✓ | ✓ | | | | | | | | | | | | |
| T104-dapagliflozin-ugt | P (tier 1) | PK-Sim (OSP) | | ✓ | ✓ | ✓ | | | | | | | | | ✓ | | | |
| T105-midazolam-cyp3a | P (tier 1) | PK-Sim (OSP) | | | | ✓ | | | | | | | ✓ | | ✓ | | | |
| C101-rivaroxaban-oral-base | A | PK-Sim 4.2 | | | ✓ | | | | | | | | | | | ✓ | ✓ | |
| C102-rivaroxaban-food-suspension | A, H | PK-Sim 4.2 | | ✓ | ✓ | ✓ | | | | | | | | | | | | |
| C103-allopurinol-metabolite | c | PK-Sim + MoBi | ✓ | | | | | | | | | | | | ✓ | | | |
| C104-paracetamol-metabolite | c | PK-Sim + MoBi | ✓ | | | | | | | | | | | | ✓ | | | |
| C105-quetiapine-ddi | P | Simcyp v11 | ✓ | | | | ✓ | ✓ | | | | | | | | | | |
| C106-quetiapine-ir-paediatric | P, H | Simcyp v11 | ✓ | | | | | | | | | ✓ | | | | | | |
| C107-quetiapine-xr | P | Simcyp v11 | ✓ | ✓ | | | | | | | | | | | | | | |
| C108-midodrine-prodrug | P, H | Berkeley-Madonna (lumped) | ✓ | | | | | | | | | | | ✓ | ✓ | | | |
| C109-mycophenolate-prodrug | P | Berkeley-Madonna (lumped) | ✓ | | | | | | | | | | | ✓ | ✓ | | | ✓ |
| C110-bambuterol-prodrug | P | Berkeley-Madonna (lumped) | | | | | | | | | | | | ✓ | ✓ | | | |
| C111-diclofenac-pellet-fasted | P, w | STELLA | ✓ | | ✓ | | | | | | | | | | | | | |
| C112-diclofenac-pellet-food | P, w | STELLA | ✓ | | ✓ | ✓ | | | | | | | | | | | | |
| **Count (13 published, excl. c/w)** | | | 6 | 4 | 4 | 4 | 2 | 1 | **0** | **0** | **0** | 1 | 1 | 3 | 5 | 2 | 2 | 1 |

Product test cases (generated data; scored separately, never evidence of fitting quality):
p2 dapagliflozin (no-IV, particle-size/dissolution, food); p3 midazolam (DDI-inhibition, metabolite); p4 voriconazole
(PGx, nonlinear); p5 digoxin (renal impairment, other-special-population).

## Gaps (published cases)
- **None:** PGx, renal impairment, hepatic impairment.
- **One:** DDI-induction (C105), paediatric with observed data (C106), EHC (C109, and the paper's model omits it),
  other-special-population (T105).
- **Two:** transporter, nonlinear, DDI-inhibition.
- Most tier-2 sources were built outside PK-Sim (Simcyp, Berkeley-Madonna, STELLA): their exposure results and
  mechanisms are comparable; their fitted parameter values are platform-specific and score as plausibility only.

These gaps are FS-09's targets.
