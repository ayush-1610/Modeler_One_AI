"""FS-17: the engine jobs of the fit loop's sensitivity and profile checks (design §6.6)."""

import hashlib
import json
from pathlib import Path
from urllib.parse import unquote, urlparse

import pytest

from modeler_contracts.runs import RUN_TASKS, EngineInput, EngineManifest, OutputFile
from modeler_orchestrator.identifiability_activities import profile_jobs, sensitivity_job, sensitivity_rows

RUN_JOB_R = Path(__file__).resolve().parents[2] / "engine-worker" / "r" / "run_job.R"
PERM = "Drug|Specific intestinal permeability (transcellular)"
LIPO = "Drug|Lipophilicity"


def _local(uri: str) -> Path:
    return Path(unquote(urlparse(uri).path))


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("MODELER_OBJECT_STORE_URI", tmp_path.as_uri())
    return tmp_path


@pytest.mark.req("FS-17")
def test_sensitivity_job_uses_existing_task(store):
    pkml = store / "S1.pkml"
    pkml.write_bytes(b"<Simulation/>")
    job = sensitivity_job(pkml.as_uri(), [PERM, LIPO], tenant_id="t1", job_id="c1-fs17-sens-S1")
    assert job.task == "sensitivity" and job.task in RUN_TASKS
    assert [(i.name, i.sha256) for i in job.inputs] == [("simulation.pkml", hashlib.sha256(b"<Simulation/>").hexdigest())]
    assert job.options["parameter_paths"] == [PERM, LIPO] and job.options["variation_range"] == 0.1
    # the options are the ones run_job.R's sensitivity task reads (locked script, not edited)
    script = RUN_JOB_R.read_text(encoding="utf-8")
    branch = script[script.index('identical(task, "sensitivity")'):script.index('identical(task, "batch")')]
    for key in ("parameter_paths", "variation_range", "number_of_steps"):
        assert f"job$options${key}" in branch
    assert 'input_path("simulation.pkml")' in branch
    with pytest.raises(ValueError, match="parameter path"):
        sensitivity_job(pkml.as_uri(), [], tenant_id="t1", job_id="x")
    with pytest.raises(ValueError, match=r"\.pkml"):
        sensitivity_job((store / "snapshot.json").as_uri(), [PERM], tenant_id="t1", job_id="x")


@pytest.mark.req("FS-17")
def test_sensitivity_rows_keep_the_terminal_half_life(store):
    csv = store / "sensitivity.csv"
    csv.write_bytes(("QuantityPath,Parameter,PKParameter,Value\n"
                     f"Organism|PeripheralVenousBlood|Drug|Plasma (Peripheral Venous Blood),{PERM},Thalf,-0.8\n"
                     f"Organism|PeripheralVenousBlood|Drug|Plasma (Peripheral Venous Blood),{PERM},C_max,0.5\n").encode())
    manifest = EngineManifest("j", "SUCCEEDED", "e", "d", "", "", {}, [OutputFile("sensitivity.csv", csv.as_uri(), "0", 1)],
                              [], {}, "")
    assert {(r.pk_parameter, r.value) for r in sensitivity_rows(manifest)} == {("Thalf", -0.8), ("C_max", 0.5)}


SPEC = {
    "simulations": [{"id": "IV", "pkml": "IV.pkml"}],
    "parameters": [
        {"name": "perm.intestinal", "unit": "cm/min", "min": 1e-6, "max": 1e-3, "start": 1e-5, "scale": "log",
         "paths": [{"simulation": "IV", "path": PERM}]},
        {"name": "phys.logp", "unit": None, "min": -1.0, "max": 5.0, "start": 1.0, "paths": [{"simulation": "IV", "path": LIPO}]},
    ],
    "output_mappings": [],
    "algorithm": "BOBYQA",
}


@pytest.mark.req("FS-17")
def test_profile_jobs_fix_one_parameter(store):
    model = EngineInput(name="IV.pkml", uri="file:///tmp/IV.pkml", sha256="b" * 64)
    grid = [1e-5, 1e-4, 5e-4]
    jobs = profile_jobs(SPEC, "perm.intestinal", grid, tenant_id="t1", round_id="r1", model_inputs=[model])
    assert len(jobs) == 3 and len({j.job_id for j in jobs}) == 3
    for job, value in zip(jobs, grid, strict=True):
        assert job.task == "parameter_identification"
        assert job.options["profile"] == {"parameter": "perm.intestinal", "value": value}
        spec_input = next(i for i in job.inputs if i.name == "pi_spec_base.json")
        assert model in job.inputs
        data = _local(spec_input.uri).read_bytes()
        assert hashlib.sha256(data).hexdigest() == spec_input.sha256
        spec = json.loads(data)
        fixed, free = spec["parameters"]
        assert fixed["min"] == fixed["max"] == fixed["start"] == value          # fixed at the grid value
        assert free == SPEC["parameters"][1]                                   # the others are still fitted
    assert SPEC["parameters"][0]["min"] == 1e-6                                  # the caller's spec is not changed
    with pytest.raises(ValueError, match="outside"):
        profile_jobs(SPEC, "perm.intestinal", [1e-2], tenant_id="t1", round_id="r1")
    with pytest.raises(ValueError, match="not a fitted parameter"):
        profile_jobs(SPEC, "Lipophilicity", grid, tenant_id="t1", round_id="r1")
    twins = {**SPEC, "parameters": [{**SPEC["parameters"][1], "name": "a b"}, {**SPEC["parameters"][1], "name": "a_b"}]}
    ids = {j.job_id for p in ("a b", "a_b") for j in profile_jobs(twins, p, [1.0, 2.0], tenant_id="t1", round_id="r1")}
    assert len(ids) == 4                                                       # similar names never share a spec
    one = {**SPEC, "parameters": SPEC["parameters"][:1]}
    with pytest.raises(ValueError, match="no other"):
        profile_jobs(one, "perm.intestinal", grid, tenant_id="t1", round_id="r1")
