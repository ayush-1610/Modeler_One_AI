# Fitting strategist: brainstorm inputs (2026-12-11)

These are the research inputs for the brainstorm on problem 2, the fitting strategist. They come from three
read-only research passes: the repo's history, the code on `main` at `0f03cb30`, and the literature and regulators.
None of this is a decision.

## A. Why features kept coming back (repo history)

| # | Pattern | Fitting examples | Root cause |
|---|---|---|---|
| P1 | Proven on fixtures, stubs or made-up data; failed on the real path | S2 was marked "Done, PK-Sim" on a known-truth recovery, then escalated on project 1 (F-43). T1 closed with "the fit itself needs PK-Sim". No automated test proves a fit inside a campaign. | "Done" accepted software evidence |
| P2 | A fix holds on one path and reopens on another | 4 of 7 "fixed" findings reopened in T66 (zip vs loose files) | Each fix was checked on one route of one project |
| P3 | Non-deterministic LLM output treated as stable | 20 vs 11 facts from the same CSR synopsis | Tests replay one recorded answer |
| P4 | Silent defaults | The strategist always takes the first rule action, because its LLM decider is never passed in. `branch`, `switch` and `switch_algorithm` are chosen but never executed: the round re-simulates the unchanged model. Retry reruns with the same seed. | Code finishes with a default instead of failing loud |
| P5 | Two writers of one value | Room vs slot agents (dose, solubility) | A new subsystem was added beside the old one, which was never retired |
| P6 | Rules cover only the cases seen so far | GFR-fraction bound took five tasks (T32–T45). `clearance_off` needs t½ AND AUC off, so T19 (t½ 3.4×, AUC 1.10) matched no rule. | Rules were written from the first example, with no case set to test them |
| P7 | Infrastructure before the science | SJ, feedback and no-regression gate built on the stub (still "partial"). FS-01..09 are benchmark scaffolding only; the 7 cases' criteria are not frozen, parts A–J are unwritten, and there is no strategist code. | The science was not decided first |
| P8 | Review rounds find the same class of bug | 7 Inputs review rounds on blinding, then T47→T52→T61→T62→T63→T67, with T72 proposed | The rule was enforced per view, not at one choke point |
| P9 | Decisions reversed | PI-3 "stay linear" was reversed by B1b; D-37 was approved as plausibility and built as a fit policy | Decided before any engine evidence |

Fitting chronology (short):
- **09-24:** campaigns stopped at S1, and the case studies ran on a one-compartment stand-in.
- **10-22:** dapagliflozin on PK-Sim ran no fit (no bounds).
- **PI review:**
  - fits are chosen by rule, not by sensitivity;
  - the identifiability checks are never fed;
  - PI-4 put two ungrouped clearances 67-fold apart, both at their bounds.
- **12-04, F-43:** permeability was not in the model.
- **12-07, T3:** fitted, but dosed as the salt.
- **12-09, T19:**
  - AUC +10 %, t½ 3.4×;
  - no rule matched;
  - Retry repeated the same fit.
- **12-10, T66:** the same as T3, so not fitting evidence.

## B. What fitting can do today (code on main)

- **Round loop:** simulate → evaluate (NCA: AUC, Cmax, tmax, t½; IV early phase and Vss) → diagnose
  (`diag_rules.yaml` v0.7, UNVERIFIED, locked) → choose.
- **Executed actions:** only `fit` and `fix_and_refit`.
- **Unexecuted actions:** branch, switch and switch_algorithm.
- **Evidence never computed:** secondary peak, accumulation, distribution shape, fed signals. The rules that use them
  never fire.
- **No stepwise accumulation:** each `fit X` replaces the fitted set instead of adding to it.
- **Optimiser:** always BOBYQA, 200 evaluations. HJKB and DEoptim exist in `run_pi.R` but are never selected. The
  multi-start is sized for 40 evaluations per start, which does not match.
- **Bounds:**
  - order: strategist → CPF fit policy → plausibility → error;
  - source: `fit_bounds.yaml` v0.2 (UNVERIFIED);
  - default 0.1–10×; GFR-fraction ceiling 1/(FF×fu).
- **Builder:** what it can and cannot express.

| Area | State |
|---|---|
| Partition and cellular permeability | Mostly the RR + PK-Sim Standard default. Other methods only via OSP import; no choice in the UI. |
| Intestinal permeability | Calculated or fitted. Segment-specific values and colon off are **not fittable** (no simulation-level path). |
| Transporters | Michaelis–Menten kcat fittable. Hill and vesicular can be placed but **not fitted**. |
| Enzymes | Several types. fm and fe are reference values only. |
| Renal | GFR fraction yes. Tubular secretion has **no binding**, yet it is a stage candidate. KidneyClearance is not fittable. |
| Biliary | **Not supported.** |
| Formulation | Dissolved, Weibull, particles. No table, Lint80 or zero-order release. |
| Routes | Oral and IV only. |
| Biologics | **Not supported** (`is_small_molecule: True` is hard-coded). |
| DDI | Can be built, never fitted or judged. |
| Pharmacogenomics | Partly, via upload only. |

- **Engine:**
  - versions: ospsuite 12.4.4 (PK-Sim 12.3), PI 2.2.0;
  - runs: simulate, sensitivity, population, PI;
  - timing: ~0.5 s per simulation, 47 cores on the server.
- **Golden fixtures:** 15 OSP models, Metformin among them (OSP commit 5586d01d).
  - PK-Sim Standard partitioning.
  - OCT1, OCT2 and MATE1 (Michaelis–Menten); PMAT (Hill).
  - Segment-specific gut permeabilities, colon solubility 0.

## C. What the literature and regulators say (sources in the research pass; key ones)

- **Order of fitting.** IV distribution and clearance first, then oral absorption with disposition fixed. Transporters
  and binding are added as tested hypotheses. A compound has "in most cases fewer than five" independent parameters
  (Kuepfer 2016, CPT:PSP 5:516). Fit to clinical data only what in vitro or in silico work cannot supply
  (Tsamandouras 2015, middle-out).
- **Curve shape as diagnosis.** Once IV fixes CL and Vss, the remaining oral misfit points to:
  - transport or saturation;
  - enterohepatic recycling (EHC);
  - gut loss;
  - regional absorption;
  - gastric emptying.

  Sources: Peters 2008; Davies 2010; Yáñez 2011. **No published feature → parameter table exists**: any table we
  write is our synthesis and needs the SME.
- **Identifiability first.** Run sensitivity analysis (global) before choosing what to fit (Hsieh 2018). Use profile
  likelihood (Raue 2009). Published PBPK models are often unidentifiable (Brown 2022; Yoshikado 2022). EMA warns that
  estimating more than one unknown risks non-identifiability.
- **Structural alternatives.** No partition method is consistently best (Utsey 2020; OSP docs: "no general rules").
  ICH M15: assumptions "justified, and alternatives considered".
- **Regulators.**
  - FDA 2018: parameter optimisation is described and justified; sensitivity analysis on uncertain parameters.
  - EMA 2018:
    - report the objective function, method and error model;
    - plausibility and precision of each estimate;
    - sensitivity analysis on optimised parameters over pre-specified ranges (10-fold for CYP, 30-fold for
      transporters);
    - qualification data not used in building.
  - ICH M15: model risk = influence × consequence; a predefined analysis plan; deviations justified.
  - PBBM: no consensus on validation criteria; fitted parameters must stay physiological.
- **Automation.** No peer-reviewed, regulator-evaluated autonomous PBPK fitting agent exists. LLM PK agents
  hallucinate implausible values and are not reproducible run to run (Kwack 2026; Ren 2026): human oversight is
  required.
- **Maturity.**
  - Mature: CYP DDI.
  - Established in the OSP networks: gene–drug interactions.
  - Less mature: transporters, with larger uncertainty.
  - Limited: biologics. PK-Sim has a protein model with FcRn; how target-mediated disposition is built natively is
    UNVERIFIED.

## D. Project 1 (metformin), the case in hand

| Run | AUC | Cmax | t½ ratio |
|---|---|---|---|
| T19 round 2 (perm 6.08e-7) | 1.10 | 0.96 | 3.40× |
| T66 round 2 (perm 4.536e-7) | 1.11 | 0.96 | 3.42× |

- The tail shrinks as permeability rises, so it is absorption-limited (flip-flop).
- One passive permeability cannot make an absorption window.
- The OSP model uses transporters, segment permeabilities and PK-Sim Standard partitioning, none of which S2 can
  fit or switch to today.

## E. Decided by the owner (2026-12-11, in the brainstorm)

1. **Option B: a pre-approved plan.** The plan lists, before fitting, the alternatives this drug may try, with their
   order and limits. Inside the list, the campaign runs on its own and shows the evidence for each step.
2. **Outside the list: never a silent dead end.** The strategist still names the structure it thinks is needed, backs
   it with evidence, and waits for the owner's signed change to the MAP.
3. **The plan is generated** from the drug's data and the rules, not typed by hand. The owner reviews and signs it
   before the campaign starts.
4. **Hard rule: never silently wrong.** Every stop says what is missing:
   - data;
   - a model structure PK-Sim cannot express;
   - or a parameter the data cannot pin down.

   Every value used needs a physiological justification and a source.
5. **The builder's gaps are design scope**, not "later".
6. **Where the generated plan's knowledge comes from: option C.** The sources are:
   - the delivery;
   - the rules;
   - the literature, with sources, frozen per lookup and checked by code;
   - a qualified OSP model, when one exists for the drug: its structure is the plan's first alternative, provided
     the rules find that it fits this context of use.
7. **Trust is earned on a case library run on real PK-Sim: option B.** The cases are:
   - the 15 OSP reference models, refitted from deliberately wrong starts, so the answer is known;
   - validation projects 1–5;
   - the FS literature cases already approved.

   A case passes when the strategist reaches the right structure within the acceptance criteria, or stops with the
   right reason. A rule changes only if every case still passes. Some cases stay held out until the final check. The
   design builds on the FS benchmark code.
8. **When two alternatives fit equally well: option B, a tie-break signed in the plan.** In order:
   1. prefer the alternative that independent evidence supports (the OSP model, in vitro or literature data);
   2. then the one with fewer fitted parameters;
   3. if they are still tied, carry both into validation (S5), where the held-out studies decide;
   4. if they are still tied there, stop and report both, with how far apart their predictions are for the question.

   One is never picked silently.
9. **Order of closing the gaps: option A, the shared core first, proven on metformin.**
   1. The core:
      - structure changes that run;
      - every curve signal computed;
      - stepwise fitting with identifiability checks;
      - the plan generator;
      - the case-library runner.
   2. Proof on the OSP small-molecule cases and project 1.
   3. Then the type-specific gaps, in the order the case library needs them:
      1. DDI and pharmacogenomics;
      2. renal clearance (tubular secretion, kidney-disease populations);
      3. biliary clearance;
      4. formulations and routes;
      5. biologics last.


## F. Builder and campaign gaps: running list (design scope)

| # | Gap | Today (code map, 2026-12-11) |
|---|---|---|
| G1 | Biologics (large molecules, FcRn, target-mediated disposition) | `is_small_molecule: True` hard-coded (`snapshot/builder.py:565`) |
| G2 | Biliary clearance | not supported (`feasibility.py:216-218`) |
| G3 | Tubular secretion | `elim.renal.ts_clspec` has no binding (`process_bindings.py:19-20`) but is a stage candidate |
| G4 | Transporters | Michaelis–Menten kcat fittable; Hill and vesicular placeable but not fittable (`pksim_paths.py:37-42`); none can be added by the campaign |
| G5 | Regional absorption | segment-specific permeability and colon off only via OSP import, not fittable (no simulation-level path) |
| G6 | Partition and cellular permeability method | no switch executed; only RR + PK-Sim Standard in the harvested catalog (4 models) |
| G7 | Kidney clearance process | placeable, not fittable |
| G8 | DDI | buildable, never fitted or judged; no S6 DDI template |
| G9 | Pharmacogenomics | via the upload only; intermediate metabolisers not expressible; no per-phenotype expression scaling |
| G10 | Formulations | no table, Lint80 or zero-order release; only Weibull fittable |
| G11 | Routes | oral and IV only |
| G12 | Populations | no renal-impairment population (project 5) |
| G13 | Specific binding (e.g. digoxin ATP1A2) | placeable, not a fit candidate |
| G14 | Campaign actions | only `fit` and `fix_and_refit` executed; branch, switch and switch_algorithm are chosen but not run |
| G15 | Evidence signals | secondary peak, accumulation, distribution shape and fed signals never computed |
| G16 | Stepwise fitting | each fit replaces the fitted set; no accumulation |
| G17 | Optimiser | always BOBYQA; the multi-start is sized for 40 evaluations against 200 in the spec |
| G18 | Identifiability | no sensitivity analysis before choosing; correlation checks never fed |
| G19 | Food effect | `food.fed_solubility_factor` has no PK-Sim path (project 2) |
| G20 | Harvested names | the golden catalog comes from 4 models only; new structures need their PK-Sim names harvested from the engine first |
| G21 | Structures only MoBi can build (some FS cases: C113, C118, C121; some target-mediated disposition) | not supported; stop as "not expressible (needs MoBi)" until closed, after biologics |
