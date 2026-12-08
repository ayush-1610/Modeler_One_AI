# Recorded engine output: the kidney and blood parameters of simulations PK-Sim built (T37)

Recorded 2026-12-08 in a cloud task session with `bash deploy/dev/harvest_kidney_parameters.sh` (from `main` at
`9e30907`), on the engine image built in that session from `services/engine-worker/Dockerfile` (ospsuite 12.4.4,
ospsuite.parameteridentification 2.2.0, rSharp 1.2.2, R 4.6.1, Ubuntu 24.04; image id `534922b8975a`).
`kidney-parameters.json` is the harvest as written, unedited.

The image differs from the Dockerfile in two ways, both forced by that session's network and neither in PK-Sim:
- the session's proxy CA was trusted in the build (`SSL_CERT_FILE` and friends);
- the three OSP sources came from git at the pinned revisions instead of GitHub's archive tarballs, which the
  session's proxy refuses: OSPSuite-R at commit `4f37d444ef1a299ba72ffc418ee82f049db89dd8` (the tarball's sha256 was not
  checkable; the commit id pins the same tree), OSPSuite.ParameterIdentification at `cb9e9e5859dc31732a31130f8f46307118420a65`
  (its source-tree hash `61d886a6…` matched the Dockerfile's), rSharp at tag `v1.2.2`. The Dockerfile's version check passed.

Contents (one entry per exported simulation):
- `snapshot-IV.pkml`, `snapshot-PO.pkml`: `services/engine-worker/golden/example_snapshot.json` as it is (individual
  "Adult male").
- `snapshot-iv 1000 mg, Sirtori 1978, n=5.pkml`: `services/engine-worker/golden/fixtures/Metformin-Model.json` with
  only that simulation kept (the OSP metformin model; its compound's fraction unbound is 100 %).

The names T37 uses, as PK-Sim gives them: `Organism|Kidney|GFR` (l/min, a formula of the individual),
`Organism|Kidney|Blood flow rate` (l/min, a formula), `Organism|Hematocrit` (dimensionless). These are engine outputs
for a test of how the platform reads them. They are not evidence about any project's compound.
