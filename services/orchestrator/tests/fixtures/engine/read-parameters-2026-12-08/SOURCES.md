# Recorded engine output: `read_parameters` on real PK-Sim (T34, T3-S17)

Recorded 2026-12-08 by the project owner on the Mac's Docker engine (image `modeler-engine:ospsuite-12.4.4` built from
`main` at `b4fd5f3`, PK-Sim 12.3.173), with `bash deploy/dev/check_read_parameters.sh`. Each file is the engine's
`parameters.json` as written, unedited.

- `given.parameters.json`: `services/engine-worker/golden/example_snapshot.json` as it is. Its "Measured" intestinal
  permeability (0.0002 cm/min) is read back unchanged.
- `calculated.parameters.json`: the same snapshot with its `IntestinalPermeability` alternatives removed (as the CPF
  builder writes a permeability PK-Sim calculates). The value is PK-Sim's calculated transcellular intestinal
  permeability for the OSP example compound Example-A.

These are engine outputs for a test of how the platform reads them. They are not evidence about any project's compound.
