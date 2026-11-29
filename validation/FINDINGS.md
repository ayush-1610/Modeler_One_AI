# What the validation set found in the platform

Building the five projects meant running the platform's own code on each delivery. That turned up defects and gaps
before any project was run on the server. Each is listed here with how it was found, so it can be fixed and the
project re-run.

How each was found:
- **Ran (code):** the platform's function was called with the delivery's words and gave the result shown.
- **Ran (free models):** project 1's real run on the free models (NVIDIA Nemotron Ultra; GroqCloud gpt-oss-120b for
  A9), 2026-11-28; see [RUNS.md](RUNS.md).
- **Ran (seeded room):** the room's assembly, planner and scorer were run on hand-written agent descriptions of the
  project's tables. The code's behavior is real; whether a real agent words a table the same way is not proven.
- **Read:** from reading the code, not run.

The expected results keep what a correct platform should do, so each open finding shows up as a DIFF or MISSING
until it is fixed. A finding that is a known limitation today is in the project's EXPECTED_RESULTS.md as expected.

## Wrong numbers

F1, F2 and F3 are fixed (2026-11-29); F4 is open.

| # | Finding | Project | Found | Where |
|---|---|---|---|---|
| F1 (fixed) | A binding quote that holds both a percent and the fraction ("About 91 % bound (fraction unbound 0.09)") gives fu 0.0009 from the value 0.09, or 0.91 from the value 91. Both are wrong: fu is 0.09. | 2 | Ran (code) | `dataroom/assemble.py` `fraction_unbound` |
| F2 (fixed) | A duration is read as a meal time. "eaten within 25 minutes" becomes a meal at +0.42 h, and "an overnight fast of at least 10 hours" a meal at +10 h. | 2 | Ran (code) | `dataroom/assemble.py` `meal_times` |
| F3 (fixed) | A demographics table written with decimal commas ("71,9") loses its weights: the numbers are parsed without the table's decimal comma. The individual falls back to the report's all-subject mean. | 2 | Ran (code) | `dataroom/assemble.py` `_demographics` |
| F4 | A solvate dose whose label does not say "equivalent to" would be converted as a salt (10 mg becomes 8.13 mg). Project 2's label does say it, so its card is right. | 2 | Read | the dose card |

## What cannot reach the model from the Data room

| # | Finding | Project | Found |
|---|---|---|---|
| G1 (fixed) | "Send to the model" sent only oral studies whose arms had a release from a tablet's dissolution: an IV arm was blocked ("only oral studies are sent"), an oral solution too ("has no release input"). Since 2026-11-29 each arm is sent as it was given: an IV infusion with its time (from its words, from CDISC EX's start and end times, or entered by a person), an IV bolus, an oral solution or suspension as PK-Sim's Dissolved form; each arm with its own dose, in mg from its unit; a co-medicated arm with its co-medication (the split classes it DDI). Project 3 is sent whole. | 3, 4, 5 | Ran (code) |
| G2 | A multiple-dose study is not sent (known, by design today). | 4 | Ran (seeded room) |
| G3 | Any held study stops the whole send, so project 5's healthy IV and oral study (ready to go) waits for its renal-impairment study. | 4, 5 | Ran (seeded room), Read |

## Reading and deciding

| # | Finding | Project | Found |
|---|---|---|---|
| R1 | Actual sampling times on their own sheet (a common CRO layout) are not joined to the concentrations. The room's NCA then runs on nominal times, and 15 of the client's values are "not reproduced" where 1 is expected. | 1 | Ran (free models) |
| R2 | The BE table's ratios are read without their unit ("Ratio T/R (%)" in the header): 3 rows "wrong unit". | 1 | Ran (free models) |
| R3 | The vomiting event (subject 007) and the client's statistical set were not taken from the files. The room's BE by code then includes 007 (GMR Cmax 97.55 % where the client's set gives 99.56 %). The platform supports both through quoted facts, so this depends on the model. | 1 | Ran (free models) |
| R3b | Also MISSING on that run, not yet traced to the model or to code: the salt and base molecular weights, the pKa, the dose as free base, LOT_CONFLICT (the protocol's lot "T-2317" against the CoA's "T-2311") and the NCA problem for subject 011. | 1 | Ran (free models) |
| R4 (fixed) | The route row read "Oral" for an IV arm. Each arm's route row now says how it is given ("Intravenous infusion", "Oral (solution)"). | 3, 4 | Ran (seeded room) |
| R5 (part fixed) | When days or periods become treatment codes, the room proposed the card's products in turn. A treatment whose own words give a route and form (project 3's "… + MIDAZOLAM 3 mg ORAL SYRUP") is now proposed as the one product that matches them. Project 4's day codes ("2", "4", "6") say nothing, so they are still proposed in turn. | 3, 4 | Ran (seeded room) |
| R6 | A multiple-dose study's first day in the data raises FLAG_PREDOSE ("100 % of its Cmax"). A trough at 0 h is not counted as after the dose, so the modeling set is empty. | 4 | Ran (seeded room) |
| R7 | An AUC cell with a trailing flag ("51.98*", over 20 % extrapolated) is not read as a number. | 4 | Ran (seeded room) |
| R8 | There is no genotype dimension (each arm pools EM, IM and PM) and no renal-function dimension. Since 2026-11-29 such a study is held back with why (SPECIAL_POPULATION, GENOTYPE_GROUPS) instead of being sent as one healthy mean that would be fitted. Urine amounts and CL/F rows are not given to the scorer. | 4, 5 | Ran (seeded room) |
| R9 | A Word protocol and its PDF export are not paired as the same content (the PDF's text carries the page header and footer). | 2 | Ran (code) |
| R10 | No data request is raised for the CYP2C19 kinetics: a qualitative metabolism statement counts as covering the requirement. | 4 | Ran (seeded room) |
| R11 | A CDISC PCTPT written "5 MIN" next to PCTPTNUM 0.083 would fail the time check (tolerance 1e-6). The project writes PCTPT in hours to avoid it. | 3 | Read |

## The question and Start

| # | Finding | Project | Found |
|---|---|---|---|
| Q1 | The applications keywords read the question in ways the modeller must correct on Start: | | Ran (code) |
| | "CYP2C19" (a pharmacogenomics question) is read as a DDI question. | 4 | |
| | "with food" drafts APP-12 food effect, APP-03 and a fed scenario. | 3 | |
| | A food-effect question also drafts APP-14 virtual BE. | 2 | |
| | Only APP-08 is drafted; APP-01 must be added. | 5 | |
| Q2 | Start's scenarios take one route per study, so an oral arm of an IV and oral study may be drafted as an infusion. | 4 | Read |

## The value scorer

| # | Finding | Project | Found |
|---|---|---|---|
| S1 | For CDISC data the scorer takes no arm from EX, no matrix from PCSPEC and no LLOQ for a censored value. Project 3's key therefore leaves arm and matrix empty and writes BLQ as "BLQ". | 3 | Ran (code) |
| S2 | A PK unit is compared by its spelling ("hr" is not "h"). Each key writes units as the file does. | 1 | Ran (code) |

## Fixed

| # | Finding | Fixed in |
|---|---|---|
| — | A6 cleared a regulator the files name when the agent gave no quote (project 1: "submitted to the FDA"). | 25ba3b4 |
| F1, F2, F3 | fu from a quote with a percent and a fraction; durations read as meal times; decimal-comma demographics dropped. | 2026-11-29 |
| G1, R4 | IV arms and oral solutions sent from the room, each arm's route, infusion time, form, dose and co-medication. | 2026-11-29 |
| R5 (part) | A treatment's own route and form words pick its product. | 2026-11-29 |
| — | A dose's unit was not converted (a dose in µg was sent as mg): converted to mg now, a unit outside the mass table blocks. | 2026-11-29 |
