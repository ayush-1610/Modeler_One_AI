# Validation set

Five synthetic client deliveries, each a complete project that tests the platform end to end:
1. the client's files and the zip to upload;
2. the Data room's reading and decisions, Start, Inputs and Review & sign;
3. the campaign on PK-Sim;
4. the results each step must reach, written by construction from the generator's truth.

- **How to run and check a project:** [GUIDE.md](GUIDE.md).
- **The projects:** `projects/NN-name/` (each with its README.md and `expected/EXPECTED_RESULTS.md`).
- **The checker:** `check_project.py` (every stage against `expected.json`). The value scorer
  (`python -m modeler_project.value_score`) checks every value against `value_key.xlsx`.
- **The generator:** `generator/` (one module per project, seeded; `build_all.py` writes `projects/`, byte for byte the
  same on every rebuild).
- **What the set found in the platform:** [FINDINGS.md](FINDINGS.md). **The runs so far:** [RUNS.md](RUNS.md).

Every drug is real and every number is generated. The sponsors, CROs and products are invented. These are software
test data: never a real study, never a PBPK result. Every document says so in its footer.
