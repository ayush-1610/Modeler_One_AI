"""Read the simulated individuals' kidneys from PK-Sim for a plan, before its MAP is signed (T37, owner 2026-12-08).

The GFR fraction's ceiling 1 / (FF × fu) (MS-01 v1.4 §2.2) needs each individual's total GFR and renal plasma flow,
which exist only in the model PK-Sim builds. One simulate job builds every study's individual of the draft MAP (each
scenario as it would be simulated, all at once) and the engine reads back GFR, kidney blood flow and hematocrit by
PK-Sim's harvested names (`pbpk_domain.kidney`, `run_job.R` `read_parameters`). Nothing is computed here: every number
is the engine's, and which engine ran (real PK-Sim or a software fixture) is recorded with it.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from modeler_contracts.runs import EngineInput, EngineJob, EngineManifest
from modeler_contracts.runtime import runtime_env
from modeler_orchestrator.campaign_activities import PARAMETERS_NAME, _load_local_json
from modeler_orchestrator.local_runner import EngineRun, default_engine, engine_identity

SNAPSHOT_NAME = "snapshot.json"
READ_STAGE = "S1"   # every scenario relabelled to one stage, so one snapshot holds every study's individual


def read_kidneys(*, cpf_json: str, map_json: str, tenant_id: str, job_id: str,
                 engine: EngineRun | None = None) -> dict[str, Any]:
    """Each study's simulated individual's kidney as PK-Sim built it: {individuals: {study_id: {simulation, gfr_l_min,
    blood_flow_l_min, hematocrit}}, problems, engine_kind, engine, read_at}. A study that could not be built or read is
    named in `problems` (and then the plan takes no ceiling)."""
    from pbpk_domain.campaign.map import MapDocument
    from pbpk_domain.campaign.round_build import ScenarioBuildError, build_stage_snapshot
    from pbpk_domain.cpf import CPF
    from pbpk_domain.kidney import READ_PARAMETERS, readings

    identity = engine_identity(engine)
    answer: dict[str, Any] = {"individuals": {}, "problems": [], "engine_kind": identity["kind"],
                              "engine": identity["command"], "read_at": datetime.now(UTC).isoformat(timespec="seconds")}
    cpf = CPF.model_validate_json(cpf_json)
    # one simulation per study (the MAP plans a study at every stage it trains or validates; its individual is the same)
    scenarios = list({s.study_id: s.model_copy(update={"stage": READ_STAGE})
                      for s in reversed(MapDocument.model_validate_json(map_json).scenarios)}.values())[::-1]
    if not scenarios:
        answer["problems"].append("the plan's MAP simulates no study")
        return answer
    try:
        built = build_stage_snapshot(cpf, scenarios, stage=READ_STAGE, skip_unbuildable=True)
    except (ScenarioBuildError, ValueError) as exc:   # the builder refuses what it would have to invent
        answer["problems"].append(f"the individuals could not be built: {exc}")
        return answer
    answer["problems"].extend(n for n in built.notes if n.startswith("NOT SIMULATED"))

    root = runtime_env().object_store_root()
    base = Path(root.removeprefix("file://")) if root.startswith("file://") else Path(tempfile.mkdtemp(prefix="kidney-"))
    work = base / "tenants" / tenant_id / "kidney-reads" / job_id
    work.mkdir(parents=True, exist_ok=True)
    snapshot = work / SNAPSHOT_NAME
    built.snapshot.dump(snapshot)
    job = EngineJob(job_id=job_id, tenant_id=tenant_id, task="simulate",
                    inputs=[EngineInput(name=SNAPSHOT_NAME, uri=snapshot.as_uri(),
                                        sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest())],
                    outputs_uri=(work / "out").as_uri(), options={"read_parameters": [dict(p) for p in READ_PARAMETERS]},
                    timeout_s=600)
    manifest: EngineManifest = (engine or default_engine())(job)
    if manifest.status != "SUCCEEDED":
        answer["problems"].append(f"the engine did not build the individuals ({manifest.status}): {manifest.stderr_tail[-300:]}")
        return answer
    output = next((o for o in manifest.outputs if Path(o.name).name == PARAMETERS_NAME), None)
    read = _load_local_json(output.uri) if output is not None else None
    if not read:
        answer["problems"].append("the engine read nothing back (no parameters.json)")
        return answer
    kidneys, problems = readings(read)
    answer["problems"].extend(problems)
    by_simulation = {k.simulation: k for k in kidneys}
    for simulation in built.simulations:   # a round's simulation is named by its study id (`round_build`)
        kidney = by_simulation.get(simulation)
        if kidney is None:
            answer["problems"].append(f"{simulation}: its individual's kidney was not read")
            continue
        answer["individuals"][simulation] = json.loads(kidney.model_dump_json())
    return answer
