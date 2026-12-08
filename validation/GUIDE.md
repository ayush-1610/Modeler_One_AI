# Validation projects: how to run one end to end and check it

Five synthetic client deliveries, each a full project: the client's files, the zip you upload, and the results the
platform should reach. They are software test data (every drug is real, every number is generated), never real
studies or PBPK evidence. Run one project at a time and record what you find.

| # | Folder | Drug and question | Applications (support today) | Regulator | Reaches the model from the Data room |
|---|---|---|---|---|---|
| 1 | `projects/01-metformin-vbe` | Metformin HCl IR tablet, a manufacturing site change (12 files, 1,032 key values) | APP-11 (campaign), APP-14 VBE (runs at S6) | FDA | yes |
| 2 | `projects/02-dapagliflozin-food` | Dapagliflozin tablet, a high-fat meal (12 files, 773) | APP-11 (campaign), APP-12 food effect (partial) | EMA | yes |
| 3 | `projects/03-midazolam-ddi` | Midazolam IV and oral syrup with itraconazole, a CDISC SDTM delivery (11 files, 1,770) | APP-01 (campaign), APP-03 DDI (limitation) | FDA | yes: IV (2 min, from EX), syrup as a solution, the DDI arm with its co-medication |
| 4 | `projects/04-voriconazole-pgx` | Voriconazole IV and oral, CYP2C19 genotypes, a multiple-dose study (13 files, 831) | APP-01 (campaign), APP-05 and APP-18 (limitations) | PMDA | no: held for its genotype groups (and multiple dose): enter on Inputs |
| 5 | `projects/05-digoxin-renal` | Digoxin IV and oral, renal impairment groups (13 files, 1,480) | APP-01 (campaign), APP-08 (limitation) | Health Canada | no: the renal study is held, which holds the IV/oral one too: enter on Inputs |

Start with project 1: it is the path the platform runs end to end today. Each later project tests what the platform
supports only partly, or names as a limitation.

Before you run one, read [FINDINGS.md](FINDINGS.md): what building the projects already found in the platform (some
wrong numbers among them), each with the project that shows it. [RUNS.md](RUNS.md) holds the runs so far.

## Each project folder

```
NN-name/
  README.md                       what the project is and what it tests
  client-delivery/<delivery>/     the client's files, as the client sends them (open them: they read like a real package)
  upload/<delivery>.zip           what you upload
  expected/
    EXPECTED_RESULTS.md           stage by stage, what the platform must show (read this before you start)
    expected.json                 the same, for the checker
    value_key.xlsx                every value the Data room must read, for the value scorer
```

## Before you start (once)

1. Deploy the current `main` to the server (from a checkout of `main` on your Mac):

   ```bash
   bash deploy/dev/deploy_to_server.sh
   ```

2. **On a local run** (the DEV sign-in, no Admin), check the machine, then record the permission and models:

   ```bash
   bash deploy/dev/preflight.sh          # names the exact fix for anything that would stop the run
   MODELER_DEV_AUTH=1 MODELER_READ_ROOT=<the API's store> uv run python deploy/dev/local_setup.py \
       --service groq --service nvidia --reference "synthetic demo data, no client" --chain qwen-coder
   ```

   `local_setup.py` refuses unless `MODELER_DEV_AUTH` is set and the API is local; it makes the calls Admin makes and
   audits them. Without it every local company is in-house only and the room pauses at A6. On the server, use Admin.
3. Choose the agents' models in Admin → Models: the in-house model, the free preset (made-up data may go to NVIDIA and
   GroqCloud: these projects are synthetic), or Claude (paid: only after the calibration, decision D2).
4. Have the project's `expected/EXPECTED_RESULTS.md` open beside the platform.

## Running one project

Work through the platform as a modeller would. At each step, compare the page with EXPECTED_RESULTS.md.

1. **Create the project.** On the start page, "Start from proposal": the drug name (e.g. *metformin hydrochloride*)
   and the zip from `upload/`. Note the project id in the address bar (`/projects/<id>/…`): the checker needs it.
2. **Data room: read.** The run reads every file (OCR for scans) and the agents describe them. Wait for "done".
   Check: the files read and not read, the question card, the products and their roles, the regulator.
3. **Data room: decide.** Confirm the question card, then take each decision (the suggested option unless
   EXPECTED_RESULTS.md says otherwise). Check: the analysis sets and who is excluded, the client's NCA reproduced or
   not, the BE computed by code (project 1), the dissolution and f2, the dose card, the problems raised, the data
   requests.
4. **Send to the model.** Give a reason and confirm your identity. Check: anything EXPECTED_RESULTS.md says must
   block it (projects 4 and 5 are held today: see the table above), and how each arm is sent (route, infusion time,
   form, dose, co-medication).
5. **Start.** The brief is drafted from the room: confirm each draft, give the ICH M15 ratings. Check the
   applications, the agencies, the formulation types and the scenarios.
6. **Inputs.** Enter what EXPECTED_RESULTS.md lists as still missing (the value, its unit and its source are given),
   until the inputs are ready.
7. **Review & sign.** Check the study roles, the applications pinned, the limitations; give the inputs that are never
   defaulted (e.g. the VBE's variability, trial size, seed and threshold); acknowledge the warnings; sign.
8. **Run.** Start the campaign from the signed MAP and let it finish (or stop at an escalation, and note it).
9. **Check and score** (on the server, from `~/Modeler_One_AI`):

   ```bash
   uv run python validation/check_project.py --project <project id> --expected validation/projects/01-metformin-vbe/expected/expected.json
   ```

   ```bash
   uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/01-metformin-vbe/expected/value_key.xlsx --source dataroom --tolerance 0.001
   ```

   The checker prints a line per expected item: **PASS**, **DIFF** (read, but not as expected), **MISSING** (expected,
   not found) or **NOT REACHED** (that step was not done yet). The value scorer counts every concentration, PK
   parameter, BE ratio and dissolution mean as found, wrong value, missing or unexpected.

## Reading the results

- **Data room, Start, Inputs, Review & sign**: the expected values are exact, by construction. A DIFF or MISSING is a
  finding. Look at the page, decide whether the platform or the expectation is wrong, and write it down.
- **Campaign**: the expected stage outcomes and ranges are expectations from the drug's published PK and the
  platform's current support. The first approved run on PK-Sim becomes the project's baseline. A later run that
  differs from it is a regression to explain.
- **Known gaps**, named in EXPECTED_RESULTS.md, are expected results, not failures. Examples: the cover e-mail (.eml)
  and project 3's define.xml are not read; a multiple-dose study, and a study of a special population or of genotype
  groups, is held back from the send (projects 4 and 5 enter their observed data on Inputs); DDI, pharmacogenomics,
  renal impairment and dosing regimens end as MAP limitations.
- **Open findings** ([FINDINGS.md](FINDINGS.md)) show as DIFF or MISSING until they are fixed: the expected results
  hold what a correct platform does.
- **A value-key mismatch that is only a label or a unit spelling** (the scorer's "missing rows read under other
  labels", or "wrong unit" for "hr" against "h") is a key question first: a key states only what the file states,
  as the file writes it. Check the file before calling it a reading error.

## Recording a run

For each run, keep:
- the project, the date and the platform version (`git log -1 --oneline` on the server);
- the agents' models;
- the checker's and the scorer's output (`--json` for the checker);
- your notes on each DIFF.

Add a row to [RUNS.md](RUNS.md):

| Date | Project | Version | Models | Reached | Checker PASS / DIFF / MISSING | Scorer found / wrong value / wrong unit / missing | Notes |
|---|---|---|---|---|---|---|---|

## Rebuilding the projects

The projects are generated: `validation/generator/` (one module per project, seeded). To change one, edit its module,
then:

```bash
uv run python validation/generator/build_all.py 01
```

```bash
uv run python validation/generator/read_check.py validation/projects/01-metformin-vbe
```

The build needs LibreOffice (`soffice`) for the PDFs. Every file carries one fixed date, so a rebuild changes only
what the module changed. Commit the regenerated folder with its module. The expected
results change only with the module, never by hand.
