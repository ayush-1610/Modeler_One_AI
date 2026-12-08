# Slot-first Data room (T4)

**Status:** approach B approved by the owner on 2026-12-05. Brainstorm page: `docs/brainstorm/2026-12-05-slot-first-data-room.html`.
This plan is at task level: each task's brief (`docs/tasks/T7.md` to `T19.md`) carries the detail and the task chat
writes its own steps (the coordinator writes no product code; deviation from `superpowers:writing-plans`' code-level
steps, recorded here).

## Decisions (owner, 2026-12-05; do not re-brainstorm)
1. **Slot-first.** A fixed slot list per PK-Sim building block (Compound, ADME/elimination, Expression, Formulation,
   Administration, Events, Individual/Population, Observed data) pulls values from the data pool. The client's files
   no longer decide the room's shape.
2. **Data pool vs Data room.** Every client file stays in the pool, cited. Only slot values reach the room. Q1/Q2, CMC,
   stability and similar: pool only, used as context for the MAP.
3. **Every slot ends in one of four states:** matched (one value) · differs (two side by side) · not given → literature
   · calculated / to be fitted. "Empty and unnoticed" is not a state.
4. **Agents read freely, output is fixed:** value, unit, quote, file, page, plain-English reason. Units, physical
   bounds and PK-Sim names stay deterministic (harvested, never invented).
5. **Corrections the owner accepted:** keep individual-subject data, N, SD/CV, LLOQ in the pool (hidden, not deleted);
   a tolerance per slot, client wins for product-specific values; salt factor applies to MW and dose; every slot has a
   "how filled" state.
6. **Observed data and dissolution carry metadata that split them** (owner's addition, 2026-12-05). Observed: any
   metadata column splits curves — regulatory/study identity (agency, study id, site), product (role test/reference/
   comparator/batch, dosage form/release, manufacturing scale, pre/post-change), dosing (dose, regimen SD/MD/QD/BID,
   day, route), condition (prandial state incl. meal type, sprinkled; co-administration: water, acidic beverage, PPI,
   DDI perpetrator), subjects (aggregation mean arithmetic/geometric, median, individual id; species; population;
   organ impairment, age group, sex; genotype), bioanalytics (matrix, analyte: parent/metabolite, unbound/total).
   Dissolution: each distinct profile is its own Formulation building block or run — medium (compendial pH 1.2/4.5/
   6.8/water, biorelevant FaSSGF/FeSSGF/FaSSIF/FeSSIF V1/V2), apparatus, rpm or flow, volume, surfactant and %,
   product/strength, batch/lot (biobatch, commercial, slow/fast), stability time point, multi-stage pH shift.
   PK-Sim names for these come from the engine or OSP references; where PK-Sim has no standard key the dimension is a
   custom extended property, named in the slot catalog and marked so.
7. **The page merge becomes a consequence:** the room's sections are the building blocks; Start, Inputs and Data plan
   become redirects once the room shows all they showed (one-journey P2, P12–P15 shrink to that). P6's work stays.
8. Slot rules (sources, tolerances, if-silent rules) are science content: UNVERIFIED, versioned, owner approval;
   `registry.yaml` and the S0 gate are locked.

## Out of scope (later phases)
IVIVC, PBBM tools, virtual-BE design changes, MAP/campaign UI findings of the 2026-12-04 walkthrough (their own rows).

## Tasks
T7 to T19 in `docs/plans/TRACKER.md`, under T4.

## Progress against this plan (coordinator, 2026-12-08)
| Decision | Built by | State |
|---|---|---|
| 1 Slot catalog per building block | T7, T20 (lock), T11 follow-up (catalog 0.2) | built |
| 3 Four honest states (+ `assumed`, owner 2026-12-06) | T9, T21; shown in the room's gap view T10; enforced by T11 | built |
| 5 Individuals kept, tolerance per slot, salt factor, how-filled state | T12, T7, T25, T9 | built (tolerances used only from T15) |
| 6 Observed and dissolution split dimensions | T8, T12, T13, T22 | built |
| 8 UNVERIFIED, locked, owner approval | T7, T20, T11 | in force |
| 4 Agents read freely, fixed output | T14 (running), T15, T16 | not built |
| 2 Data pool vs Data room | T14–T17 | not built: the room still holds every fact the client-first readers find |
| 7 The room as the review queue; Start, Inputs, Data plan redirect | T17, T18 | not built |
| Proof | T19 | not started |

**Tasks outside this plan.** T23–T31 come from the tracker's focus (one project end to end), not from this plan: T23 (red
browser tests after T1), T24 (`llm_check`), T25–T29 (the T3 walkthrough's MUSTs), T30 (re-run), T31 (T29 follow-up).
T25–T28 fixed today's client-first room code (`assemble.py`, `dosecard.py`) so the focus could move. What carries into
the slot model: T25's salt rule, T26's pH and lower-bound rules, T27's multi-pKa rule (each becomes a slot rule). What
the slot model may replace: T28's arm-to-product matching inside `assemble.py`.
