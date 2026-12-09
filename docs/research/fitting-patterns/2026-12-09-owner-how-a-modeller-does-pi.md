# How a modeller does parameter identification: owner's input (2026-12-09)

Recorded as given by the owner (Ayush). Input for the fitting-strategist workstream (FS), not a design decision.
The owner asked to be corrected where this is wrong; corrections go in the FS-00 brainstorm, not here.

## 1. Parameter identification (PI) as a modeller does it in PK-Sim

- **IV first.** Build the IV simulation from the building blocks and the observed IV data. Create a Parameter
  Identification, add the parameters that drive disposition (distribution and elimination; e.g. clearance, among
  others), set start values (usually the building-block values) and lower/upper bounds. PK-Sim's default bounds are
  just mathematics, with no scientific reason behind them. Choose the optimizer, run it, and the optimizer varies the
  parameters until the prediction matches the observed data.
- **Then absorption the same way**, then calibrating the other simulations, each with its own parameter set and bounds.
- **What the modeller really does is the loop around the optimizer:** choosing parameters, setting sensible bounds,
  adding and removing parameters, re-running, back and forth many times. They do it with an understanding of the drug
  and its mechanism, the biology and physiology, the project's goal and the model's application, the regulatory
  context, and the applicant's context. (See the handbook, input 2, esp. pp. 4, 7, 12, 13.)

## 2. What the owner wants from Modeler One

That modeller's work, done within biology, physiology, regulatory, project, model and applicant context, with
guardrails, comparing results and building everything needed, with the owner's approval at each step. Whether that is
one agent, several agents or something else is for the brainstorm, not decided here.

## 3. Concern with what was proposed

- T57 (a manual "free a parameter on Retry") and "Abort S2 with a reason" don't match this: a manual knob doesn't do
  the modeller's work. T57 is held, not built. S2 of project 1 stays escalated (not aborted) until this workstream
  decides.
- Questions to answer plainly first: does S2 use PK-Sim's Parameter Identification module or our own optimizer
  driving PK-Sim? Which parameters, bounds, start values and optimizer does each stage use, and who chooses them
  (fixed rules, diag_rules.yaml, an agent)? What does the current diagnosis look at, and what does it miss (e.g.
  T19's half-life 3.4x too long)? Answered in input 3.

## 4. The workstream asked for

A new, separate workstream (own ID series, own tracker section): brainstorm how a modeller does PI and fitting (IV
disposition, absorption, calibration, diagnosis by all curve metrics, sensitivity, model-structure choices such as
partition-coefficient methods, permeability methods and transporters, guardrails, the regulatory record), using this
description, the T19 walkthrough, MS-01 and diag_rules as inputs; then propose the task list for each part, each row
`proposed`. It must not disturb the Data room work (T53, T18b-1, T18b-4 and the queue continue). Build tasks start only
after approval. T30 waits for it.
