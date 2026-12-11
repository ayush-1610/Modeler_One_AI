# Fitting strategist: a modeller's fitting, planned and signed (design, 2026-12-11)

Status: **approved by the owner, 2026-12-11**, brainstormed with the owner in the T66 chat on 2026-12-11. The builder check is
done, and the owner's three answers are in. Nothing here is
built. Priority: the owner's second, after reproducible reading (T73–T90).

This is the design FS-00 asked for: "how a modeller does PI and fitting, parts A–J". The FS workstream
(`docs/plans/FS_TRACKER.md`, its own coordinator chat) owns the FS rows and the benchmark. Once this design is
approved, the FS coordinator turns it into `FS-…` build rows. This chat edits no FS file.

Inputs:
- `docs/research/fitting-strategist/2026-12-11-brainstorm-inputs.md`: the history patterns, the code map, the
  literature, the owner's decisions and the gap list G1–G20;
- `docs/research/fitting-patterns/2026-12-09-owner-how-a-modeller-does-pi.md`: the owner's account of a modeller's
  parameter identification;
- `docs/plans/FS_FITTING_STRATEGIST.md`: the benchmark.

## 1. Intent and why

The owner wants Modeler One to fit a model the way an experienced PBPK modeller does. The modeller:
1. reads from the curve what is wrong;
2. names the physiological reason;
3. changes the right parameter by a justified amount, within justified bounds;
4. adds parameters one at a time;
5. changes the model's structure when no parameter can fix it.

This must hold for any drug, route, product and BCS class. The owner wants "no mishaps or lapses" of the kind the
product keeps having, where features are patched one case at a time.

Why it is stuck today (code map, 2026-12-11):
- **Only parameter fits run.** S2 can only fit a parameter: the structure-change actions are chosen but never carried
  out, and the round re-simulates the unchanged model.
- **Half the curve evidence is never computed.** Secondary peaks, accumulation, distribution shape and the fed
  signals are missing.
- **Fits replace rather than add.** Each fit replaces the previous fitted set instead of adding to it.
- **The strategist never thinks.** Its decider is not connected, so it takes the first rule.
- **The rules miss real cases.** The rule table was written from the first examples. Project 1 (T19: AUC +10 %,
  t½ 3.4×) matched no rule.
- **Metformin needs what S2 cannot do.** Its tail is absorption-limited (flip-flop). What it needs (transporters,
  regional absorption, PK-Sim Standard partitioning) is something S2 can neither fit nor switch to.

Why features kept coming back (history, P1–P9 in the inputs):
- proof on stand-in engines and fixtures;
- rules written from the first example;
- silent defaults;
- two writers of one value;
- infrastructure built before the science was decided.

This design answers those patterns directly (section 8).

## 2. Goals, non-goals, anti-goals

Goals
- **F1 A modeller's loop.**
  - The order is disposition first, then absorption, then the rest.
  - Evidence comes from every curve feature.
  - Physiologically justified parameters and bounds are added one at a time, after a check that the data can identify
    them.
  - Structural alternatives are tried in a signed order.
- **F2 Any situation, honestly.** The design covers small molecules, biologics and biosimilars, DDI,
  pharmacogenomics, any route, any product and any BCS class, dissolution-limited included. When the platform cannot
  express what a drug needs, it says so by name (a builder gap) instead of fitting something else.
- **F3 A plan you sign, then autonomy inside it.** Before fitting, the platform generates the fitting plan and the
  owner signs it. Inside the plan the campaign runs alone and shows its evidence.
- **F4 Never silently wrong (hard rule).**
  - Every stop says what is missing: data, a structure PK-Sim cannot express, or a parameter the data cannot pin
    down.
  - Every stop names the structure the strategist thinks is needed, with its evidence.
  - Every value carries a physiological justification and a source.
- **F5 Knowledge as tested data.** What the strategist knows is versioned data (a mechanism catalog), proven on a
  case library run on real PK-Sim. No change merges if a case that passed now fails.
- **F6 Within the hour.** A campaign's fitting stages finish within the one-hour budget on the server.

Non-goals
- Reading the delivery: that is T73–T90.
- The acceptance criteria and model-risk tiers themselves: existing, SME-governed.
- The MAP's other sections.
- A new optimiser: OSP parameter identification stays the optimiser.

Anti-goals (a failure even if it works)
- A mechanism fitted to match a curve without independent support while an equally good supported one exists
  (compensation).
- A stop that says only "no rule matched", "escalated" or "at bound".
- A value without a source, or a bound with no physiological reason (PK-Sim's default bounds are "just mathematics",
  as the owner's note says).
- A rule added for one drug that breaks another case.
- An AI-proposed value or mechanism used without code checks and the owner's signature.

## 3. Constraints

- **Real evidence only.** Only real PK-Sim results count; the stub and analytical engines are test fixtures.
- **Engine names only.** PK-Sim names, paths and units come from the engine or the golden snapshots, never invented.
  A new structure first has its names harvested (gap G20).
- **Locked files change in their own PRs.** This design changes several: `docs/PBPK_MODELING_WORKFLOW.md` (MS-01,
  SME-governed, copied into every MAP), `campaign/map.py`, `diagnostics.py`, `rulesets/diag_rules.yaml`, `cpf/build.py`,
  `snapshot/builder.py`, `pksim_paths.py` and `r/*.R`, and `split.py` if the owner chooses a selection role (§12).
  Each change gets its own PR with the owner's approval, a CHANGELOG entry and refreshed hashes. The owner allowed
  this on condition: "don't disturb anything which is in base".
- **What "base" means here (my call):** the parts that stay as they behave today, except where this design names a
  change.
  - Engine and image.
  - The builder's existing output: every tier-0 round trip that passes today still passes, identically.
  - Acceptance and model-risk tiers.
  - The split, M15 and reproducibility gates.
  - Both audit chains, signatures and auth.
- **Science content is SME-governed.** The mechanism catalog, its bounds and the tie-break order stay `UNVERIFIED`
  until the SME signs, and are versioned.
- **Part 11.** The fitting plan is signed. Changing it is a signed amendment, and every decision is in the audit
  trail.
- **ICH M15, EMA 2018, FDA 2018.**
  - A predefined plan, with alternatives considered and deviations justified.
  - Sensitivity analysis on optimised parameters.
  - Report the objective function, optimiser and error model, and the plausibility and precision of each estimate.
  - Validate on data not used in fitting.
- **Engine.** ospsuite 12.4.4 (PK-Sim 12.3), parameter identification 2.2.0. About 0.36 s per evaluation, 47 cores on
  the server.
- **The hour (my call).** The one-hour budget is the campaign's simulations and fits on the server, S0–S7, as the
  owner's runtime priority says. Generating the plan before signature (literature, the OSP tier-0 round trip) is not
  counted. A campaign resumed after an amendment keeps its budget per stage (6.5). When the budget runs out, the stop
  says what was tried and what was left.
- **Benchmark.** The FS benchmark rules hold: 1 in 4 cases held out (owner, 2026-12-09); criteria frozen by hash
  before a run.

## 4. Approaches (the owner chose 2, 2026-12-11)

| Approach | How | Trade-off |
|---|---|---|
| 1. Extend in place | keep `diag_rules.yaml` and the stages; make structure actions run, compute the missing signals, add a rule per gap | least new code, but it keeps the pattern that made the patching (each situation another global rule); a per-drug signed plan does not fit a global table |
| **2. A plan-driven strategist on top of the existing engine** | a mechanism catalog (data), a plan generator, a signed fitting plan in the MAP, a plan runner over the existing simulate / fit / evaluate machinery, and a case-library gate | matches every decision below; knowledge lives in one tested place; the cost is several locked files in owner-approved PRs, and S2 behaves differently only once the core is in |
| 3. Rebuild the campaign | a new loop replacing S0–S7 | cleanest, but it discards qualified, locked machinery (acceptance, split, M15, reproducibility gates) |

## 5. Decided by the owner (2026-12-11)

1. **A pre-approved plan (B).** Inside it, the campaign runs alone, with evidence.
   - This supersedes "the owner's approval at each step" in the 2026-12-09 note. The owner approves once, at the
     plan, and again at every amendment.
2. **No silent dead end.** Outside the plan, the strategist names the structure it thinks is needed, backs it with
   evidence, and waits for the owner's signed change to the MAP.
3. **The plan is generated** from the drug's data and the rules, not typed by hand. The owner reviews and signs it
   before the campaign.
4. **Hard rule: never silently wrong.**
   - Every stop says what is missing: data, a structure PK-Sim cannot express, or a parameter the data cannot pin
     down.
   - Every value has a physiological justification and a source.
5. **The builder gaps G1–G20 are design scope.**
6. **Knowledge sources (C).**
   - The delivery (frozen readings).
   - The rules.
   - The literature, with sources, frozen per lookup and checked by code.
   - A qualified OSP model, when one exists. Its structure is the plan's first alternative, provided it suits this
     context of use.
7. **Trust is earned on a case library run on real PK-Sim (B).**
   - Cases: the OSP library models, validation projects 1–5 and the FS literature cases.
   - Some cases are held out.
   - No regression: a change merges only if every case that passed still passes.
8. **The tie-break is signed in the plan (B).** In order:
   1. prefer the alternative with independent support (OSP model, in vitro data, literature);
   2. then the one with fewer fitted parameters;
   3. then carry both into validation, where held-out studies decide. Those studies are labelled "selection" and are
      not counted as final validation. If none remain for final validation, the report says so;
   4. if still tied, stop and report both, with how far apart their predictions are for the question.
9. **Order (A).**
   - First, the shared core, proven on metformin. Per decision 11, the core includes metformin's G4, G5 and G6.
   - Then the type-specific gaps, in the order the case library needs them: DDI and pharmacogenomics → renal (tubular
     secretion, kidney-disease populations) → biliary → formulations and routes → biologics.
10. **Approach 2.**
11. **The first proof (B).** Metformin's needs (G4, G5, G6) are in the core; the proof is the OSP metformin model
    rebuilt (tier 0) and refitted on its own published data (tier 1); project 1 runs as a product test.
12. **Tie-break data (a):** a "selection" role, kept apart from final validation.
13. **Bounds without a physiological limit:** a cited empirical range, labelled; a person's bound is a signed plan
    amendment.

## 6. The design

### 6.1 The parts

```
 delivery (frozen readings) ─┐
 literature (frozen lookups) ├─► PLAN GENERATOR ──► FITTING PLAN (in the MAP) ──► owner signs
 OSP model (tier-0 checked) ─┤        ▲                                │
 mechanism catalog ──────────┘        │                                ▼
        ▲                             │                          PLAN RUNNER
        │                             │      (existing simulate / PI / evaluate / acceptance)
  CASE-LIBRARY GATE                   │                                │
  (FS benchmark, real PK-Sim)         └──── outside the plan: named ◄──┤
                                             structure + evidence      ▼
                                             → signed amendment   THE RECORD (audit, M15 report)
```

### 6.2 The mechanism catalog (the knowledge, as data)

Versioned YAML, one entry per mechanism, `UNVERIFIED` until the SME signs, then locked. Each entry has:
- **identity:** `id`, `family` (distribution · elimination · absorption · formulation · binding · interaction ·
  population · large-molecule) and a plain-English name;
- **signature:** the evidence pattern that points to it, in terms of the evidence signals (6.3) with direction and
  size, plus the data the pattern needs to be seen (e.g. IV data, two dose levels, fed and fasted arms);
- **reason:** the physiological explanation in words, with its sources;
- **realisation:** how PK-Sim builds it (building blocks, processes and parameters by their harvested names), and
  `expressible: yes | needs builder work (G#)`;
- **parameters:** each with its start-value source and bounds, both with sources and a physiological reason. Bounds
  are physiology, never "0.1–10×". Where physiology gives no limit, a cited empirical range is allowed, labelled
  "empirical, no physiological limit", for example EMA 2018's 10-fold for CYP and 30-fold for transporters (owner,
  2026-12-11). A person's own reasoned bound for one project is a signed plan amendment, so the plan stays the one
  writer of bounds;
- **identifiability notes:** known correlations (e.g. Ki and kinact; uptake clearance vs metabolism), and the data that
  separates them;
- **cases:** the case-library cases that prove the entry, and the version.

Today's `diag_rules.yaml` rules and `fit_bounds.yaml` ranges become catalog entries (with their sources) or are dropped
with a reason. A mechanism proposed by the AI or found in the literature that is not in the catalog never becomes a
runnable alternative by itself. It goes to the owner and the SME as a proposed entry.

### 6.3 The evidence (curve signals)

Code computes, for every observed dataset against its simulation:
- **ratios:** AUC, Cmax, tmax, terminal t½;
- **phase bias:** absorption, distribution and elimination, from residuals over time;
- **shape:** lag, secondary peaks, early/late shape;
- **dose:** dose proportionality across doses, accumulation over multiple doses;
- **food:** fed vs fasted differences;
- **IV vs oral:** consistency between the two;
- **flip-flop test:** the terminal slope's sensitivity to absorption parameters. That is how metformin's tail was
  recognised (t½ shrank as permeability rose).

Each signal is defined once, with its threshold, and tested on cases. It is computed whenever its data exists (no
signal "never set"). A signal that cannot be computed because the data is absent is recorded as "not observable", and
the plan says which mechanisms that leaves unseparated.

### 6.4 The plan generator

Inputs:
- **the drug's frozen facts and data inventory:** IV or not, dose levels, food, DDI, genotypes, populations, sampling
  length;
- **the question:** the context of use and model risk, with its acceptance criteria;
- **literature lookups:** the drug's known enzymes, transporters, binding and absorption sites, each with its paper,
  frozen per lookup;
- **an OSP model,** when one exists, only after it passes the tier-0 round trip through our builder.

Output: the **fitting plan**, per stage in the expert order:
1. disposition: distribution and elimination, on IV data where it exists;
2. absorption and formulation;
3. the remaining studies: food, DDI, genotypes, populations.

Each stage carries:
- the base structure;
- the ordered alternatives, each a catalog entry or combination with its reason, sources and "needs builder work"
  flag;
- each alternative's candidate parameters, with bounds and sources;
- the identifiability rule;
- the signed tie-break order;
- the acceptance criteria (from model risk);
- the held-out data;
- the time estimate.

The AI searches the literature and drafts alternatives. Code checks every draft before it enters the plan:
- the source exists (DOI or PMID resolves; the quoted value is in it where the text is available);
- the mechanism is in the catalog;
- PK-Sim can build it;
- the values sit inside the catalog's physiological bounds.

A draft that fails a check is shown in the plan as rejected, with the reason. It is never dropped silently.

**Literature is optional (my call).** On-prem and air-gapped installs may have no search. The plan is then generated
from the delivery, the rules and the catalog only, and it says so on its first page. Its alternatives are generic
mechanisms, with no named transporter unless the delivery names one.

**Which stages the plan covers (my call).** The plan and runner decide every stage that fits: S1, S2, S3 (formulation
and fed), SM (metabolites) and SJ (joint refinement). No stage keeps a separate decider. DDI, genotype and
special-population studies stay validation (S6) by default, as MS-01 says today. A plan may list fitting one of their
parameters only where no in vitro value exists. That study is then labelled training in the split, signed with the
plan, and reported as such.

### 6.5 The signed fitting plan

The plan is a section of the MAP, signed with it (Part 11). It is versioned, and it changes only by a signed amendment.
An alternative flagged "needs builder work" stays in the plan, visible. The campaign cannot run it and says so when it
would be next.

**After a signed amendment, the campaign resumes (my call).**
- **Resume point:** it restarts from the first stage whose plan section the amendment changes.
- **Earlier stages:** they keep their results when their plan section is unchanged, checked by hash.
- **Records:** the campaign records the plan version per stage, not one version for the whole campaign.
- **Locked file:** today `MapDocument.revise` invalidates every campaign bound to the old version, so this changes
  `map.py` in its own approved PR.

**A structure outside the catalog (answered by decision 2).** The signer may add an expressible structure to one
project's plan by a signed amendment. It is labelled "project-only, not in the catalog, UNVERIFIED", runs like any
alternative, and is reported as such. It is proposed to the catalog afterwards, and becomes a catalog entry only with
its case and the SME's review.

### 6.6 The plan runner (the modeller's loop)

For each stage:
1. **Simulate the base structure.** Compute the evidence (6.3) and check acceptance. If it passes, go to the next
   stage.
2. **Rank alternatives.** Rank the plan's alternatives by how well their signatures match the evidence. An alternative
   whose signature contradicts the evidence is skipped, with the reason recorded.
3. **For each alternative,** in order and in parallel where cores allow:
   1. Build it through the CPF builder.
   2. Run a sensitivity analysis on its candidate parameters (the engine's `sensitivity` task).
   3. **Fit stepwise.** Add the most sensitive parameter the data can identify, then fit. Keep earlier parameters.
      Check identifiability after each fit: the correlation matrix from parameter identification, plus profile
      likelihood on the top candidates when the budget allows. Remove a parameter that becomes non-identifiable.
      Stop adding when acceptance is met, or when no identifiable parameter improves the objective by more than the
      plan's threshold.
   4. Use multi-start. The optimiser comes from the catalog entry (BOBYQA by default; a global optimiser for
      multimodal entries). It runs through `run_pi.R`.
4. **Choose by the signed tie-break.** If still tied, carry both alternatives into validation (S5).
5. **A value at its bound is a stop reason, not a result.** A physiological bound being hit means the structure is
   wrong, or the data is.

Today's stages (S0–S7, `campaign/map.py`) remain the frame. S1 and S2 run their parts of the plan. The existing split,
acceptance and M15 gates are unchanged.

### 6.7 Stops (never silent)

Every stop has exactly one reason class:
- **data missing,** naming the data that would separate the alternatives;
- **structure not expressible,** naming the builder gap (G#);
- **parameter not identifiable,** naming the parameters and their correlation.

Every stop also gives:
- the structure the strategist thinks is needed (from the catalog, or a proposed entry);
- the evidence for it;
- what the owner can do: sign an amendment, supply data, or approve builder work.

"No rule matched" cannot happen. Evidence that matches no catalog signature is itself a stop of the first two
classes, with the evidence pattern shown.

**Every other stop (my call).** The three classes above are the owner's "what is missing". Two more classes cover
stops that are not about the model, so each stop has exactly one of five classes:
- **needs your decision:**
  - the evidence points to a catalog structure that is expressible but not in the signed plan (an amendment);
  - a tie is still open after the signed tie-break;
- **run problem:** the budget ran out, or the engine or build failed. It is said as such, and is never a modelling
  conclusion.

The other stops the runner can meet map onto the classes:

| Stop | Class |
|---|---|
| A parameter at its physiological bound | "structure not expressible" or "needs your decision", naming the structure the evidence points to; "data missing" only if the evidence says the data is the cause |
| Every alternative tried, acceptance not met | "structure not expressible" (the structure needed is not buildable or not in the catalog), or "data missing" (alternatives cannot be separated) |
| VPC coverage or S5 failure | evidence for one of the first two classes, named |

Every case's answer key uses these five classes.

### 6.8 The case-library gate

The gate is built on the FS benchmark:
- the case schema and validator (FS-01);
- the runner and report (FS-04);
- the baseline (FS-06);
- the tiers: tier 0 build fidelity, tier 1 OSP re-fit, tier 2 published cases.

A case passes when the strategist reaches the published or known structure within the frozen criteria, or stops with
the right reason class. A change to the catalog, the evidence or the runner merges only if:
- every case that passed still passes;
- the held-out cases stay unseen until the final check.

**How the gate runs (my calls):**
- **No answer leaks.**
  - Each case lists its answer sources: the paper or papers it came from, and for tier 1 the OSP model itself.
  - In a benchmark run, the plan generator is barred from those sources, by DOI, PMID and model id, and from the
    benchmark corpus.
  - The path with an OSP model is proven separately, by tier 0 and by a product test.
  - The difference from production is explicit and recorded in each run's report.
- **Signing in benchmark runs.** A benchmark run works in a benchmark tenant. Its plans are signed by a benchmark
  signature type, recorded as such, which can never sign a production MAP. The generated plan, the lookups and the AI
  drafts are frozen per case and run, so a rerun replays them.
- **Cadence.**
  - Every catalog, evidence or runner PR runs the cases tagged with the mechanisms it touches, on the server.
  - A full run happens at each milestone.
  - Merging needs the subset green and no earlier pass lost.
- **Held-out cases.**
  - Each milestone (the core, then each gap) has its own held-out cases, 1 in 4 of its cases, picked by the owner.
  - They are opened at that milestone's final check.
  - A gap without a held-out case of its own gets one before its work starts.

The cases at hand:
- OSP tier 1: T101–T105 (digoxin, clarithromycin, raltegravir, dapagliflozin, midazolam). Five of the 15 library
  models pass tier 0 today. The other ten need builder work, and that work is part of gap closing.
- FS literature cases: C101–C123 as extracted.
- Validation projects 1–5 (product test cases, scored separately).

### 6.9 The record

Every plan, step, evidence signal, fit, rejected alternative, tie-break and stop is written to the audit trail and
feeds the M15 report:
- the alternatives considered;
- the objective function, optimiser and error model;
- each estimate's plausibility and precision;
- the sensitivity analysis on optimised parameters;
- validation on held-out data.

A run is reproducible: a seeded optimiser, the versioned catalog, frozen readings and lookups, and the image digest.

### 6.10 What happens to today's pieces

| Piece | Becomes |
|---|---|
| `diag_rules.yaml` | It stops deciding. Its rules become catalog signatures, or are dropped with a reason. The file stays readable for history. |
| `fit_bounds.yaml` | Its ranges become catalog bounds, with sources. |
| `strategist.py`, the first-rule choice | Replaced by the plan runner |
| `campaign_activities.py` actions | Every action the plan can choose is executed. An unexecutable action is a stop, never a re-simulation of the same model. |
| T56 (fit the GFR fraction), T57 (a manual "free a parameter") | Superseded. Closed when the FS rows start. |
| Project 1's S2 escalation | Answered by the first proof (section 7) |
| MS-01 (`docs/PBPK_MODELING_WORKFLOW.md`) and `fit_bounds.yaml` | MS-01 v2 (SME-governed, owner approval, its own PR): the stage frame stays, and the decider becomes the signed plan. MS-01 §2.2's bounds move into the catalog. `fit_bounds.yaml` and its mirror test retire with it. |
| The old diag-rules loop | Kept unchanged only for two things: MAPs signed under MS-01 v1.4 until they are re-signed under v2, and the FS-06 baseline run. It is then removed, so two deciders never run side by side. |

### 6.11 Closing the builder gaps

Each gap closes the same way, in one owner-approved PR per gap, in the decided order:
1. harvest the PK-Sim names from the engine (G20);
2. extend the builder;
3. add the catalog entry;
4. add at least one case that proves it, passing on real PK-Sim.

The shared core comes first (G14–G18: actions that run, all signals, stepwise fitting, the optimiser, identifiability),
then the gaps in the order of section 5, item 9.

## 7. Proving it (the first proof, metformin; owner's choice B, 2026-12-11)

Metformin's needs are part of the core. Besides G14–G18, the core closes:
- **G4:** transporters, Hill kinetics included, fittable;
- **G5:** regional absorption, segment permeabilities, fittable;
- **G6:** the switch between partition and cellular-permeability methods.

The proof:
1. **Tier 0.** The OSP metformin model (`golden/fixtures/Metformin-Model.json`, OSP commit 5586d01d) is rebuilt
   through our builder and passes the round trip.
2. **Tier 1.**
   - The case: its fitted values are reset and hidden, and it becomes a tier-1 case on its own published data
     (39 simulations, 95 observed datasets). Its held-out studies are picked by the owner before the run.
   - The run: the strategist runs it on real PK-Sim. Its plan generator is barred from the OSP model itself (6.8).
   - The pass: it reaches the published structure within the frozen criteria, or stops with the right class.
3. **Project 1, as a product test.** Its data is generated, so it is not evidence of fitting quality. It runs through
   the web app on the server:
   - the plan is generated (the OSP structure first, after tier 0) and signed;
   - the runner reaches acceptance or stops with the right class, shown in the app.
4. **The core's benchmark.**
   - The FS-06 baseline (today's pipeline) is compared with the strategist on the five tier-1 cases plus metformin.
   - The core's held-out cases are opened last.

Done for the core means:
- metformin passes tier 0 and tier 1;
- the strategist beats the baseline on the core's cases;
- no case fails silently;
- every stop has one of the five classes and a named structure.

## 8. How this stops the back-and-forth (history patterns)

| Pattern | Answer here |
|---|---|
| P1 proven on stubs / fixtures | a case passes only on real PK-Sim; the gate runs the server's engine |
| P2 one route only | cases enter through the normal intake (FS-03), so the reading work (T89) covers both routes |
| P3 AI output treated as stable | the AI only drafts; code checks; lookups are frozen; the plan is signed |
| P4 silent defaults | the reason classes are the only way to stop; "no rule matched" cannot happen; every action chosen runs |
| P5 two writers | one catalog, one plan, one runner; `diag_rules` and `fit_bounds` stop deciding |
| P6 rules from the first example | an entry merges only with its cases, and only if every passing case still passes |
| P7 infrastructure before science | the catalog's science (signatures, bounds) is SME-reviewed and proven on cases before it is trusted |
| P8 the same bug class each review | the stop rule is one choke point (6.7), not a check in each place |
| P9 decisions reversed | decisions are tested on cases before they are made final |

## 9. Honest limits

- **"Never fails" cannot be promised.** Some deliveries do not contain enough to separate mechanisms. Some drugs need
  biology that PK-Sim (or MoBi) or the data cannot express. The promise is the hard rule: it never fails silently, and
  every stop says why and what would fix it.
- **The strategist knows only what the catalog and the literature hold.** A truly new mechanism shows up as an
  unmatched evidence pattern, a stop of the first or second class, not as a guess.
- **Biologics need a different PK-Sim model type** (large molecule, FcRn) and the most new harvesting. They come last
  by the owner's order, and until then the plan says "needs builder work (G1)".
- **Structures only MoBi can build are gap G21 (my call),** in scope and closed after biologics. Examples: several
  approved FS cases (C113, C118, C121), and some target-mediated disposition. Until then such a structure stops as
  "structure not expressible (needs MoBi, G21)".

## 10. What the builder decides

- The catalog schema details, file layout and loader.
- The evidence signals' exact formulas and thresholds, which are tested on cases and are science content for the SME.
- The plan's storage format inside the MAP.
- The runner's scheduling across cores within the hour.
- The AI prompts and the literature-check details.
- How FS rows split the work (the FS coordinator).

## 11. Calls I made (not discussed with the owner; open to correction)

- **The fitting plan is a section of the MAP,** not a separate document, so one signature and one amendment process
  cover it.
- **A value at its physiological bound is a stop, not a result.**
- **Stepwise fitting adds the most sensitive identifiable parameter first,** and stops on a pre-specified improvement
  threshold.
- **An OSP model is used as the first alternative only after it passes the tier-0 round trip through our builder.**
- **AI-proposed mechanisms outside the catalog are proposals for the SME,** never runnable alternatives.
- **Today's S0–S7 stage frame stays.** The plan fills S1 and S2's fitting; S5's validation decides unresolved ties.
- **T56 and T57 are superseded.**
- **This design is FS-00's answer.** The FS coordinator turns it into FS rows.

From the builder check (2026-12-11):
- "Base" is defined in §3. MS-01 v2 changes the decider. The old loop stays only for v1.4 MAPs and the FS-06
  baseline, then is removed (6.10).
- The hour covers S0–S7 simulations and fits, not generating the plan (§3).
- After an amendment the campaign resumes, and the plan version is recorded per stage (6.5).
- There are five stop classes: the owner's three, plus "needs your decision" and "run problem" (6.7).
- Literature is optional, and the plan says when it was not available (6.4).
- The plan covers every fitting stage. DDI, genotype and population studies stay validation unless the signed plan
  says otherwise (6.4).
- In benchmark runs, the answer's sources are barred, plans are signed by a benchmark signature type, and runs are
  frozen and replayed. Tagged subsets run per PR and a full run per milestone. Each milestone has its own held-out
  cases (6.8).
- MoBi-only structures are gap G21, after biologics (§9).

## 12. Open for the owner (from the builder check)

1. **The first proof: decided (owner, 2026-12-11), B.** Metformin's needs (G4, G5, G6) are in the core, and the proof
   is the OSP metformin model at tier 0 and tier 1, with project 1 as a product test (§7).
2. **Tie-break step 3: decided (owner, 2026-12-11), a.** Studies that choose between tied structures get a
   "selection" data role, kept apart from final validation. This changes `split.py` (locked) in its own approved PR.
   If no study remains for final validation, the report says so.
3. **Bounds where physiology gives no limit: decided (owner, 2026-12-11).**
   - A cited empirical range is allowed, labelled "empirical, no physiological limit" (e.g. EMA's 10-fold for CYP,
     30-fold for transporters).
   - A person's reasoned bound is a signed plan amendment (6.2).

Nothing is left open.
