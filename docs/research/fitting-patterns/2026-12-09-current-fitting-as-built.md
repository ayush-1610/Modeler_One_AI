# How S0–S7 fit today (as built, main 06d86c43, 2026-12-09)

Read from the code. Input 3 for the FS brainstorm. File references are repository-relative.

## Engine
- Fits run in **OSP's own Parameter Identification package** (`ospsuite.parameteridentification` 2.2.0, R) on PK-Sim
  12.3: the same PI as PK-Sim's module, driven from R, not the desktop GUI (`services/engine-worker/r/run_pi.R:31-35, 351-352`).
- A thin subclass (`TransformedParameterIdentification`, `run_pi.R:241-290`) only lets the optimizer move log(value)
  and group factors; objective, residuals and weights are the package's. Values go in the parameter's base unit
  (`run_pi.R:301-323`).
- Python never runs a PBPK optimizer. It only draws the start values: a Latin hypercube, 4–32 starts sized to the time
  budget (`packages/pbpk-domain/src/pbpk_domain/fitting.py:48-54, 116-140`).
- Algorithm: **always BOBYQA, 200 evaluations** (`fit_spec.py:223-224`; caller never overrides,
  `campaign_activities.py:388-389`). HJKB and DEoptim exist in `run_pi.R` but are never chosen.

## Stages (plan hard-coded in `packages/pbpk-domain/src/pbpk_domain/campaign/map.py:45-82`)
| Stage | Fits | Candidate parameters |
|---|---|---|
| S0 | no fit | readiness only |
| S1 IV | up to 4 rounds | hepatic clspec / kcat, total hepatic clearance, transporter kcat, logP, GFR fraction, tubular secretion clspec, cellular permeability, fu |
| S2 oral fasted | up to 4 rounds | intestinal permeability, solubility, EHC fraction, hepatic Km / Vmax, transporter kcat (+ clearance tokens if the signed CPF allows S2 to move them) |
| S3 formulation / fed | up to 2 rounds | Weibull t50 and shape, fed solubility factor (no engine binding yet) |
| SM / SJ | metabolite fit; one joint fit of every S1–S3 fitted parameter, equal study weights, S1 kept inside its 95% CI | |
| S4 / S5 | simulate and judge, no fit | |
| S6 | local sensitivity + uncertainty (n=200) | |
| S7 | report and package | |

## Who chooses
- **Which parameter:** `diag_rules.yaml` gives an ordered list of permitted actions per diagnosis, filtered to what
  this CPF can fit (`diagnostics.py:233-286`, `campaign_activities.py:886-920`). `strategist.decide` would use an LLM
  decider if given one; none is connected (`local_runner.py:1053`), so it **takes the first action not yet tried**
  (`services/agents/src/modeler_agents/strategist.py:112-122`). In practice: a fixed rule.
- **Bounds:** the signed plan's fit policy (a person, or MS-01 §2.2 defaults in `fit_bounds.yaml`, e.g. intestinal
  permeability [1e-7, 1e-2], clspec [1e-4, 1e2], logP ±1.5, Weibull 0.5–2×; anything else 0.1–10×). GFR fraction
  [0, 1/(FF×fu)] with FF from PK-Sim's individual. Scale log for relative or positive bounds, linear for additive.
- **Starts:** the CPF value clamped into bounds, replaced by LHS draws for each multi-start.

## Only the actions `fit` and `fix_and_refit` are carried out
`FIT_OPS = ("fit", "fix_and_refit")` (`campaign_activities.py:222`). The ruleset's `switch_algorithm` (DEoptim),
`branch` (partition / permeability method) and the like are chosen but **never executed**: the round just
re-simulates the unchanged CPF. (General bug.)

## Retry
Retry resumes the escalated stage from its CPF with `actions_tried=[]`, no override, the same seed
(`local_runner.py:626-628, 1353-1397`; `fitting_activities.py:36`). Same parameters, bounds, algorithm and starts →
the same diagnosis. This is why the owner's Retry on S2 changed nothing.

## Diagnosis
- Reads predicted/observed AUC, Cmax, tmax, terminal t½ (NCA λz), IV early ratio, Vss ratio, dose-normalised AUC trend,
  and fit signals: at-bound, |r| > 0.95 pairs, start agreement, CI width (`diagnostics.py:118-210`).
- **Half-life counts only together with AUC:** `clearance_off` fires only when t½ and AUC are both out of [0.8, 1.25]
  in the same direction (`diagnostics.py:135-140`). T19 S2: t½ 3.4× too long, AUC 1.10 → no rule matched → escalate.
- Never set by the pipeline: `secondary_peak`, `accumulation_off`, `permeability_shape_off`, fed signals. Their rules
  never fire.
- No residual-pattern analysis (by time segment, early vs late) beyond these ratios.
- Sensitivity runs only in S6 and after an S5 failure, never inside a fitting stage to rank candidates.

## Model structure
Partition and permeability methods are fixed at build (Rodgers & Rowland, PK-Sim Standard; `snapshot/builder.py:50-53`).
Transporters are never added or removed; only `transp.<name>.kcat` can be fitted.

## T19 S2 in this light
Round 1 baseline AUC ratio 0.40. Round 2 fitted intestinal permeability only (32 starts, 69% agreement) → AUC 1.100,
Cmax 0.964, t½ 3.4× → escalated. Because the walkthrough's S2 fitted absorption on top of an S1 that was skipped (no
IV data), a disposition error (t½) had nowhere to go.

## Stale doc
`docs/CONTINUATION_PACKAGE.md` P5 row (~line 1019) says `run_pi.R` never receives the scale; it does now
(`fit_spec.py:263-268`).
