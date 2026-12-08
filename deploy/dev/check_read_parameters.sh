#!/usr/bin/env bash
# Check run_job.R's read-back of parameters (T34, T3-S17) on REAL PK-Sim: the engine image under Docker (the Mac) or
# the server's engine. Two simulate jobs on the OSP example snapshot (services/engine-worker/golden/example_snapshot.json,
# compound Example-A, simulations IV and PO):
#   1. as it is: its "Measured" intestinal permeability, 0.0002 cm/min, must be read back as 0.0002 cm/min (checks the
#      path, the unit conversion and the file);
#   2. with its IntestinalPermeability alternatives removed (as the CPF builder writes a permeability PK-Sim calculates):
#      the value read back is PK-Sim's calculated one, printed with MS-01's check [1e-7, 1e-2] cm/min.
# Each job's parameters.json is kept under the output directory printed at the end: the recorded engine output the
# Inputs row is later tested against. Nothing here is computed: every number is the engine's.
#
#   bash deploy/dev/check_read_parameters.sh                        # Docker PK-Sim (deploy/dev/docker_engine.sh)
#   ENGINE="Rscript $PWD/services/engine-worker/r/run_job.R" bash deploy/dev/check_read_parameters.sh   # an engine host
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
engine="${ENGINE:-}"   # empty: deploy/dev/docker_engine.sh
out="$(mktemp -d "${TMPDIR:-/tmp}/read-parameters-XXXXXX")"
path="Example-A|Specific intestinal permeability (transcellular)"

python3 - "$repo/services/engine-worker/golden/example_snapshot.json" "$out" "$path" <<'PY'
import copy, hashlib, json, pathlib, sys
source, out, path = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
snapshot = json.loads(source.read_text(encoding="utf-8"))
calculated = copy.deepcopy(snapshot)
calculated["Compounds"][0].pop("IntestinalPermeability", None)
for name, snap in (("given", snapshot), ("calculated", calculated)):
    job_dir = out / name
    (job_dir / "out").mkdir(parents=True)
    file = job_dir / "snapshot.json"
    file.write_text(json.dumps(snap), encoding="utf-8")
    job = {"job_id": f"read-parameters-{name}", "task": "simulate", "outputs_dir": str(job_dir / "out"),
           "inputs": [{"name": "snapshot.json", "path": str(file), "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}],
           "options": {"read_parameters": [{"path": path, "unit": "cm/min"}]}}
    (job_dir / "job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")
PY

for name in given calculated; do
  echo "== $name: running the engine"
  if [ -n "$engine" ]; then (cd "$out/$name" && $engine "$out/$name/job.json")
  else (cd "$out/$name" && bash "$repo/deploy/dev/docker_engine.sh" "$out/$name/job.json"); fi
done

python3 - "$out" "$path" <<'PY'
import json, pathlib, sys
out, path = pathlib.Path(sys.argv[1]), sys.argv[2]
ok = True
for name in ("given", "calculated"):
    read = json.loads((out / name / "out" / "parameters.json").read_text(encoding="utf-8"))
    if sorted(read) != ["IV", "PO"]:
        print(f"{name}: read back for {sorted(read)}, not the snapshot's IV and PO"); ok = False
    for simulation, values in read.items():
        v = values.get(path)
        if v is None:
            print(f"{name} / {simulation}: NOT READ"); ok = False; continue
        check = ("== 0.0002 (the snapshot's)" if abs(v["value"] - 0.0002) < 1e-12 else "!= 0.0002") if name == "given" \
            else ("within [1e-7, 1e-2] cm/min" if 1e-7 <= v["value"] <= 1e-2 else "OUTSIDE [1e-7, 1e-2] cm/min")
        ok &= not check.startswith("!=")   # the calculated value is reported, not judged here
        print(f"{name} / {simulation}: {v['value']:g} {v['unit']} (base {v['base_value']:g} {v['base_unit']}) {check}")
print(f"recorded engine output: {out}/<given|calculated>/out/parameters.json")
sys.exit(0 if ok else 1)
PY
