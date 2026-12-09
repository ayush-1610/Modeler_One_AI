# T18 parity list: Start, Inputs, Data plan against the Data room

Draft for the owner's signature (2026-12-09, base `origin/main` `74ebd69`). No redirect is added until this is signed.
"Room today" is read from `apps/web/components/dataroom/` and the API layout (`pm/dataroom/layout.py`). Test = the
Playwright spec that must pass in the room before the old route becomes a 308.

## Finding that decides the plan
The room today has **no** Question, Model risk, What is modelled, Drug identity, Waiting-on-you, Data requests or CPF
sections. Those are one-journey P12, P13, P15 and P10, none built. Only the slot map (T10, T17) and the existing
Model Input Data sections exist. So most rows below are **Missing**: a redirect now would drop features. T18's brief
says redirects follow "once the room shows all they showed"; that build is larger than T18.

Owner decision needed: **(A)** T18 adds the missing sections first (a set of new tasks, one per block); **(B)** T18
redirects only rows already Present, and the rest stay on the old pages (Start, Inputs, Data plan stay in the nav).

## Start (`/projects/{id}/start`)
| # | Old feature | Room today | Status | Room target |
|---|---|---|---|---|
| S1 | Drug name, files list, link to library | Header, Intake files | Present (files); name in header | Overview |
| S2 | Question (QoI text), context of use, confirm/edit with source chip | Question card on Overview (confirm only) | Partial: no edit of context of use | `?section=question` |
| S3 | Applications, disposition pathways (kind, name, add, save) | Applications decision card | Partial: pathways editor missing | `?section=question` |
| S4 | Model risk (ICH M15): ratings, tier, reason, internal target, suggested-vs-kept | none | Missing | `?section=risk` |
| S5 | What is modelled: product, formulation types, routes (add/change), dose, nonlinearity, scope gates | Products, Dose basis decisions | Partial: routes, formulation types, gates missing | `?section=scope` |
| S6 | Intake status (agent off, last run failed, why) | Run banner in Intake | Partial | Overview |
| S7 | Fill from the Data room / Read the proposal again | Run button (reads delivery, not the proposal) | Partial: no proposal re-read | Overview |
| S8 | Confirm all N drafts as shown (OJ5 narrows it) | none | Missing | `?section=waiting` |
| S9 | Room advice where Start and room differ | n/a once one record | Drop (one-journey §3) | none |
| S10 | Start-not-done count; Continue to Inputs | Step bar | Present as step state | header |
| S11 | Question source peek over the page | Source drawer | Present | n/a |
| S12 | Send to the model reachable from the room (T3-S12) | Publish card in Model inputs | Present; no test from Overview | Overview button + test |
| S13 | Zip on the Start-a-project form marked as proposal (T3-S4) | Form (`DropFiles.tsx`) says a zip is never the proposal | Missing | project start form + test |

## Inputs (`/projects/{id}/inputs`, tabs todo, compound, formulations, studies, individuals, settings, files)
| # | Old feature | Room today | Status | Room target |
|---|---|---|---|---|
| I1 | To do list, status filter, "only needs me" | Needs-you list on Overview | Partial: three lists, one-journey P10 | `?section=waiting` |
| I2 | Compound cards: values, picked source, edit, accept evidence | Substance values, slot map review (T17) | Partial: CPF value and source after send missing | `?section=inputs` |
| I3 | Product / formulation cards, release model choice (D1) | Release, Products sections, inputs_choices | Present | `?section=release` |
| I4 | Dissolution notes and profiles | Dissolution part (T13, T22) | Present | `?section=release` |
| I5 | Studies tab: design, food, dose, demographics, add data menu | Clinical sections, Observed | Partial: edit of study record after send missing | `?section=design` |
| I6 | Observed datasets, reading tray, sheets on arrival | Observed (T12) | Present | `?section=observed` |
| I7 | Individuals tab (population, sex) | none | Missing | `?section=design` |
| I8 | Settings: solver, tolerance, line to change | none | Missing | `?section=inputs` |
| I9 | Client files by area, unplaced files, cite a client file | Files section | Partial: by-area grouping | `?section=files` |
| I10 | Ask the client / ask literature / value reuse | Data requests at section end | Partial: reuse missing | `?section=requests` |
| I11 | Blinded study masking and follow | none checked | Unknown, needs check | `?section=design` |
| I12 | Status strip: ready, missing, to confirm, in model | Slot states | Partial | header |
| I13 | Start-not-done banner | Gone with S10 | Drop | none |

## Data plan (`/projects/{id}/data-plan`)
| # | Old feature | Room today | Status | Room target |
|---|---|---|---|---|
| D1 | Requirements list from the brief, status per item, filter | none | Missing | `?section=needs` |
| D2 | Who provides each item; covered or open | Room checklist (different list) | Missing | `?section=needs` |
| D3 | Link each item to its Inputs area | none | Missing | `?section=needs` |
| D4 | "No plan yet" empty state linking to Start | none | Missing | `?section=needs` |

## Counts and tests
Missing: S4, S8, S13, I7, I8, D1 to D4. Partial: S2, S3, S5, S6, S7, I1, I2, I5, I9, I10, I12. Present: S1, S10 to S12, I3,
I4, I6. Every row needs a Playwright test in the room before its old route redirects (54 existing specs mention
`/inputs`, `start-*.spec.ts` and `data-plan.spec.ts` move with it).

## Sign-off (owner, 2026-12-09)
Option A, staged: build the missing room sections, redirect each old page only after all its rows pass a Playwright test
in the room. Order: T18a Data plan, T18b Start, T18c Inputs. All rows agreed as written except S9 (dropped) and I13
(dropped). I11: check first and report; it must not regress. S4 (model risk, ICH M15) changes only with the owner's
explicit approval, stays UNVERIFIED, bumps the ruleset version (locked files).

## Progress
| Task | Rows | Status |
|---|---|---|
| T18a | D1 to D4 | Present in the room, tested in `e2e/data-plan.spec.ts`; `/data-plan` answers 308 (merged 2026-12-09, `363a851`) |
| T18b | S2 to S8, S12, S13 | ready |
| T18c | I1, I2, I5, I7 to I12 | ready |
