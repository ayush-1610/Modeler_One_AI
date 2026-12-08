"""T37: before the MAP is signed, one engine job builds every study's simulated individual and reads back its GFR,
kidney blood flow and hematocrit by PK-Sim's harvested names. The engine here is injected and answers with the values
real PK-Sim gave for the OSP example individual (fixtures/engine/kidney-parameters-2026-12-08): the test is of how the
platform asks and reads, never a PBPK result."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from modeler_contracts.runs import EngineJob, EngineManifest, OutputFile
from modeler_orchestrator.kidney_read import read_kidneys
from pbpk_domain.campaign.map import generate_map
from pbpk_domain.campaign.split import (
    Demographics,
    FoodState,
    FormulationKind,
    QuestionOfInterest,
    Route,
    Sex,
    StudyRecord,
    split_studies,
)
from pbpk_domain.cpf import CPF, ParameterRecord, ParameterStatus, Provenance
from pbpk_domain.kidney import READ_PARAMETERS
from pbpk_domain.m15 import Rating

pytestmark = pytest.mark.req("T-13")
RECORDED = Path(__file__).parent / "fixtures" / "engine" / "kidney-parameters-2026-12-08" / "kidney-parameters.json"


def _inputs() -> tuple[str, str]:
    prov = Provenance(source_type="measured", reference="Example 2020")
    cpf = CPF(compound="Example-A", parameters=tuple(
        ParameterRecord(id=pid, value=v, unit=u, status=ParameterStatus.FIXED, provenance=prov)
        for pid, v, u in (("phys.mw", 408.5, "g/mol"), ("phys.logp", 2.6, "Log Units"), ("bind.fu", 0.02, None),
                          ("phys.solubility.ref", 0.1, "mg/ml"), ("perm.intestinal", 2e-4, "cm/min"))))
    adult = Demographics(sex=Sex.MALE, age_years=35.0)
    studies = [StudyRecord(study_id=sid, n=12, design="SD", route=route, dose_mg=5.0, formulation=FormulationKind.SOLUTION,
                           food_state=FoodState.FASTED, n_timepoints=15, demographics=adult,
                           **({"infusion_time_min": 5.0} if route is Route.IV_BOLUS else {}))
               for sid, route in (("iv", Route.IV_BOLUS), ("po", Route.ORAL))]
    m = generate_map(compound="Example-A", cpf=cpf, studies=studies, split=split_studies(studies, QuestionOfInterest()),
                     objective="predict", context_of_use="MIDD", food_effect_in_question=False, model_risk=Rating.MEDIUM,
                     engine_image_digest="sha256:abcd", software_versions={"ospsuite": "12.4.4"})
    return cpf.model_dump_json(), m.model_dump_json()


def _engine(asked: list[EngineJob], *, drop: str | None = None):
    recorded = json.loads(RECORDED.read_text(encoding="utf-8"))["snapshot-IV.pkml"]

    def run(job: EngineJob) -> EngineManifest:
        asked.append(job)
        out = Path(job.outputs_uri.removeprefix("file://"))
        out.mkdir(parents=True, exist_ok=True)
        snapshot = json.loads(Path(job.inputs[0].uri.removeprefix("file://")).read_text(encoding="utf-8"))
        names = [s["Name"] for s in snapshot["Simulations"]]   # the engine answers per simulation, by its name
        read = {name: {p["path"]: recorded[p["path"]] for p in READ_PARAMETERS} for name in names if name != drop}
        (out / "parameters.json").write_text(json.dumps(read), encoding="utf-8")
        return EngineManifest(job_id=job.job_id, status="SUCCEEDED", engine_id="pksim", image_digest="", started_at="",
                              finished_at="", inputs={}, warnings=[], engine_info={}, stderr_tail="",
                              outputs=[OutputFile(name="out/parameters.json", uri=(out / "parameters.json").as_uri(),
                                                  sha256="", size_bytes=0)])
    return run


def test_every_study_s_individual_is_built_once_and_read_by_pk_sim_s_names(tmp_path, monkeypatch):
    monkeypatch.setenv("MODELER_OBJECT_STORE_URI", tmp_path.as_uri())
    cpf_json, map_json = _inputs()
    asked: list[EngineJob] = []
    answer = read_kidneys(cpf_json=cpf_json, map_json=map_json, tenant_id="t1", job_id="k1", engine=_engine(asked))
    (job,) = asked
    assert job.task == "simulate" and job.options["read_parameters"] == [dict(p) for p in READ_PARAMETERS]
    assert set(answer["individuals"]) == {"iv", "po"} and answer["problems"] == []
    assert answer["individuals"]["iv"]["gfr_l_min"] == pytest.approx(0.116620408947542)   # the engine's number, unchanged
    assert answer["engine_kind"] == "injected"    # never read as PK-Sim's: the plan takes no ceiling from it


def test_a_study_whose_individual_was_not_read_is_said(tmp_path, monkeypatch):
    monkeypatch.setenv("MODELER_OBJECT_STORE_URI", tmp_path.as_uri())
    cpf_json, map_json = _inputs()
    answer = read_kidneys(cpf_json=cpf_json, map_json=map_json, tenant_id="t1", job_id="k2", engine=_engine([], drop="po"))
    assert set(answer["individuals"]) == {"iv"} and any(p.startswith("po:") for p in answer["problems"])
