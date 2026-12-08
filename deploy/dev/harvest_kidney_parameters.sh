#!/usr/bin/env bash
# T37 harvest on REAL PK-Sim: the names, units and values of the simulated individual's kidney blood flow, GFR and
# hematocrit, which the GFR-fraction ceiling 1 / (FF × fu) needs (docs/tasks/T37.md; CLAUDE.md: never invent PK-Sim
# names). Two simulate jobs export their pkml; harvest_kidney_parameters.R then lists the kidney and blood parameters
# of each built simulation:
#   1. example   services/engine-worker/golden/example_snapshot.json as it is (Example-A, individual "Adult male",
#                simulations IV and PO);
#   2. metformin services/engine-worker/golden/fixtures/Metformin-Model.json, only its simulation
#                "iv 1000 mg, Sirtori 1978, n=5" (the OSP metformin model; fu ≈ 1).
# The output directory printed at the end holds kidney-parameters.json (the recorded engine output T37's tests read)
# and each job's own files. Nothing here computes a value: every number is the engine's.
#
#   bash deploy/dev/harvest_kidney_parameters.sh            # Docker PK-Sim (deploy/dev/docker_engine.sh), the Mac
#   ENGINE="Rscript $PWD/services/engine-worker/r/run_job.R" bash deploy/dev/harvest_kidney_parameters.sh   # an engine host
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
engine="${ENGINE:-}"   # empty: deploy/dev/docker_engine.sh
image="${MODELER_ENGINE_IMAGE:-modeler-engine:ospsuite-12.4.4}"
out="$(mktemp -d "${TMPDIR:-/tmp}/kidney-parameters-XXXXXX")"
metformin_simulation="iv 1000 mg, Sirtori 1978, n=5"

python3 - "$repo/services/engine-worker/golden" "$out" "$metformin_simulation" <<'PY'
import hashlib, json, pathlib, sys
golden, out, keep = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
example = json.loads((golden / "example_snapshot.json").read_text(encoding="utf-8"))
metformin = json.loads((golden / "fixtures" / "Metformin-Model.json").read_text(encoding="utf-8"))
metformin["Simulations"] = [s for s in metformin["Simulations"] if s["Name"] == keep]
assert len(metformin["Simulations"]) == 1, f"Metformin-Model.json has no simulation {keep!r}"
for name, snap in (("example", example), ("metformin", metformin)):
    job_dir = out / name
    (job_dir / "out").mkdir(parents=True)
    file = job_dir / "snapshot.json"
    file.write_text(json.dumps(snap), encoding="utf-8")
    job = {"job_id": f"kidney-parameters-{name}", "task": "simulate", "outputs_dir": str(job_dir / "out"),
           "inputs": [{"name": "snapshot.json", "path": str(file), "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}],
           "options": {"export_pkml": True}}
    (job_dir / "job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")
PY

for name in example metformin; do
  echo "== $name: running the engine"
  if [ -n "$engine" ]; then (cd "$out/$name" && $engine "$out/$name/job.json")
  else (cd "$out/$name" && bash "$repo/deploy/dev/docker_engine.sh" "$out/$name/job.json"); fi
done

echo "== listing the kidney and blood parameters of the built simulations"
script="$repo/deploy/dev/harvest_kidney_parameters.R"
dirs=("$out/example/out" "$out/metformin/out")
if [ -n "$engine" ]; then
  Rscript "$script" "$out/kidney-parameters.json" "${dirs[@]}"
else
  as_caller=()
  [ "$(uname -s)" = "Linux" ] && as_caller=(--user "$(id -u):$(id -g)" -e HOME=/tmp)
  docker run --rm -i --init --platform linux/amd64 -v "$out:$out" -v "$script:/harvest.R:ro" -w "$out" \
    ${as_caller[@]+"${as_caller[@]}"} -e LC_ALL=en_US.UTF-8 \
    "$image" Rscript /harvest.R "$out/kidney-parameters.json" "${dirs[@]}"
fi

python3 - "$out/kidney-parameters.json" <<'PY'
import json, re, sys
harvest = json.load(open(sys.argv[1], encoding="utf-8"))
for pkml, params in harvest.items():
    print(f"\n{pkml}")
    for path, p in params.items():
        if re.search(r"GFR|flow|Hematocrit|plasma", path, re.I):
            shown = p["display_value"] if isinstance(p["display_value"], (int, float)) else "?"
            print(f"  {path}: {p['value']} {p['unit']} ({shown} {p['display_unit']})"
                  f"{'  [formula]' if p['is_formula'] else ''}")
PY
echo
echo "recorded engine output: $out/kidney-parameters.json"
echo "commit it as services/orchestrator/tests/fixtures/engine/kidney-parameters-<date>/kidney-parameters.json"
