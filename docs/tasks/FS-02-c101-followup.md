# FS-02 follow-up: C101 / C102 rivaroxaban: owner's roles, the |PE| < 10 % criteria, freeze

Why: the owner decided (2026-12-11, `docs/plans/FS_TRACKER.md` "Decisions"): fasted tablets (Fig 3a–b) and fed 10 mg
(Fig 3c, may hold Study E data) = development; fed 20 mg (Fig 3d) = C102's evaluation arm; `IR/XR` off C102; and the
acceptance rule for every case is |PE| < 10 % for AUC and Cmax of every arm (FS-28 on `main`). The FS-02 criteria
proposals (0.67–1.5-fold, GMFE ≤ 2) are replaced.

Read: `docs/tasks/FS-LAUNCH.md`; `CLAUDE.md`; your context in `docs/plans/FS_TRACKER.md` (Decisions); 
`docs/research/fitting-patterns/cases/README.md`; `validation/benchmark/` (`validate_case.py`, freezing);
`cases/C101-rivaroxaban-oral-base/`, `cases/C102-rivaroxaban-food-suspension/` (incl. `extraction/README.md`); how
FS-05 and FS-02b wrote `pe_limit_pct: 10` criteria (e.g. `cases/T105-*/criteria.yaml`, `cases/C113-*/criteria.yaml`).

Do: set the evidence roles as decided (record the reason for Fig 3c in `case.yaml`); remove `IR/XR` from C102; write both
`criteria.yaml` with `pe_limit_pct: 10` (strict) for AUC and Cmax on every arm that has observed data, M15 rating medium
labelled "proposed by FS"; then freeze both with `validate_case.py --freeze`, naming the owner decision line
(2026-12-11) as the approval. CHANGELOG entry; FS tracker row FS-02 (batch 1 follow-up).

Done when: both cases validate and report FROZEN; `tests/validation` passes; `make lint` green.

Out of scope: other cases; any product code; `docs/plans/TRACKER.md`.

Model / risk: Sonnet / normal (docs + benchmark data). Branch `fs/02-c101-followup`, merged into `main`.
