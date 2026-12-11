"""FS-17 (G18): the engine jobs behind the fit loop's identifiability checks (design §6.6, step 3).

- `sensitivity_job`: the engine's existing `sensitivity` task (`run_job.R`, locked, unchanged) on one exported simulation;
  its CSV is read back by `sensitivity_rows`, keeping the terminal half-life for the flip-flop signal.
- `profile_jobs`: repeated parameter identifications with one parameter fixed at each grid value (its min, max and
  start set to the value) and the others fitted as before, for `pbpk_domain.campaign.identifiability.profile_flat`.
  No R change: each grid point is its own `pi_spec_base.json`. A zero-width bound is how the spec fixes a value; that
  the optimiser accepts it is to be confirmed on the engine before the plan runner (FS-21) relies on it.

The rules themselves (what is identifiable, when a profile is flat) are in `pbpk_domain.campaign.identifiability`.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import unquote, urlparse

from modeler_contracts.runs import EngineInput, EngineJob, EngineManifest
from modeler_contracts.runtime import runtime_env
from pbpk_domain.atomic_io import atomic_write_text
from pbpk_domain.campaign.identifiability import TERMINAL_HALF_LIFE_PK
from pbpk_domain.campaign.prediction import SENSITIVITY_PK, SENSITIVITY_VARIATION, SensitivityRow, parse_sensitivity

SENSITIVITY_STEPS = 2  # as S6 and the S5 feedback run it (package_activities._sensitivity_job)


def _path(uri: str) -> Path:
    return Path(unquote(urlparse(uri).path))


def _sha256(uri: str) -> str:
    return hashlib.sha256(_path(uri).read_bytes()).hexdigest()


def sensitivity_job(snapshot_uri: str, parameter_paths: Sequence[str], *, variation_range: float = SENSITIVITY_VARIATION,
                    tenant_id: str, job_id: str, outputs_uri: str | None = None, timeout_s: int = 1800) -> EngineJob:
    """The engine's local sensitivity of the simulation's plasma PK to `parameter_paths` (engine paths, as a library
    PI or an engine harvest names them). `snapshot_uri` is the simulation as the engine exported it (.pkml): the
    sensitivity task loads `simulation.pkml`, not a PK-Sim snapshot."""
    paths = list(parameter_paths)
    if not paths:
        raise ValueError("a sensitivity job needs at least one parameter path")
    if len(set(paths)) != len(paths):
        raise ValueError(f"parameter paths repeated: {paths}")
    if not _path(snapshot_uri).name.lower().endswith(".pkml"):
        raise ValueError(f"{snapshot_uri}: the sensitivity task runs on an exported simulation (.pkml)")
    if not (math.isfinite(variation_range) and variation_range > 0):
        raise ValueError(f"variation_range must be a finite value > 0, not {variation_range}")
    root = runtime_env().object_store_root()
    return EngineJob(
        job_id=job_id, tenant_id=tenant_id, task="sensitivity",
        inputs=[EngineInput(name="simulation.pkml", uri=snapshot_uri, sha256=_sha256(snapshot_uri))],
        outputs_uri=outputs_uri or f"{root}/tenants/{tenant_id}/identifiability/{job_id}",
        options={"parameter_paths": paths, "number_of_steps": SENSITIVITY_STEPS, "variation_range": variation_range},
        timeout_s=timeout_s,
    )


def sensitivity_rows(manifest: EngineManifest) -> list[SensitivityRow]:
    """The rows of a finished sensitivity job: S6's AUC and Cmax plus the terminal half-life (`Thalf`)."""
    out = next((o for o in manifest.outputs if Path(o.name).name == "sensitivity.csv"), None)
    if out is None:
        raise ValueError(f"{manifest.job_id}: the engine produced no sensitivity.csv")
    return parse_sensitivity(_path(out.uri).read_bytes(), pk_parameters=(*SENSITIVITY_PK, TERMINAL_HALF_LIFE_PK))


def _fixed_spec(fit_spec: dict, parameter: str, value: float) -> dict:
    """A copy of the PI spec with `parameter` (a fitted parameter or a group's factor) fixed at `value`."""
    spec = copy.deepcopy(fit_spec)
    entries = {p["name"]: p for p in spec.get("parameters") or []}
    groups = {g["name"]: g for g in spec.get("groups") or []}
    entry = entries.get(parameter) or groups.get(parameter)
    if entry is None:
        raise ValueError(f"{parameter!r} is not a fitted parameter or group of the spec")
    if entry.get("group"):
        raise ValueError(f"{parameter!r} is a member of group {entry['group']!r}: profile the group's factor instead")
    free = [n for n, p in entries.items() if n != parameter and not p.get("group")] + \
           [n for n in groups if n != parameter]
    if not free:
        raise ValueError(f"the spec fits no other parameter than {parameter!r}: a profile needs one left to fit")
    if not (math.isfinite(value) and float(entry["min"]) <= value <= float(entry["max"])):
        raise ValueError(f"{parameter!r} = {value} lies outside its bounds [{entry['min']}, {entry['max']}]")
    if entry.get("scale") == "log" and value <= 0:
        raise ValueError(f"{parameter!r} is log-scaled: {value} must be > 0")
    entry.update(min=value, max=value, start=value)
    return spec


def profile_jobs(fit_spec: dict, parameter: str, grid: Sequence[float], *, tenant_id: str, round_id: str,
                 model_inputs: Sequence[EngineInput] = (), seed: int = 1, timeout_s: int = 2700) -> list[EngineJob]:
    """One parameter identification per grid value, `parameter` fixed at it and the spec's other parameters fitted as
    before (their bounds and starts unchanged). The objectives, in grid order, feed `profile_flat`."""
    specs = [_fixed_spec(fit_spec, parameter, float(v)) for v in grid]  # every grid point is checked before any is written
    root = runtime_env().object_store_root()
    # readable and unique: two names that reduce to the same characters still get their own directory and job ids
    slug = f'{re.sub(r"[^A-Za-z0-9._-]+", "_", parameter)}-{hashlib.sha256(parameter.encode()).hexdigest()[:8]}'
    jobs = []
    for index, (value, spec) in enumerate(zip(grid, specs, strict=True)):
        base = f"{root}/tenants/{tenant_id}/fits/{round_id}/profile-{slug}/p{index:03d}"
        spec_uri = f"{base}/pi_spec_base.json"
        atomic_write_text(_path(spec_uri), json.dumps(spec, indent=2, sort_keys=True))
        jobs.append(EngineJob(
            job_id=f"{round_id}-profile-{slug}-p{index:03d}", tenant_id=tenant_id, task="parameter_identification",
            inputs=[EngineInput(name="pi_spec_base.json", uri=spec_uri, sha256=_sha256(spec_uri)), *model_inputs],
            outputs_uri=f"{base}/out",
            options={"start_index": index, "start_values": {}, "seed": seed,
                     "profile": {"parameter": parameter, "value": float(value)}},
            timeout_s=timeout_s,
        ))
    return jobs
