"""T34 (T3-S17): a round asks the engine to read back the intestinal permeability PK-Sim calculates, and the values come
from the engine's own `parameters.json`. The recorded files are real PK-Sim output (12.3.173, 2026-12-08, see
fixtures/engine/read-parameters-2026-12-08/SOURCES.md); nothing here computes a value."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from modeler_contracts.runs import EngineManifest, OutputFile
from modeler_orchestrator.campaign_activities import read_back_parameters, read_back_values
from pbpk_domain.cpf import CPF, ParameterRecord, ParameterStatus, Provenance

pytestmark = pytest.mark.req("T-13")
RECORDED = Path(__file__).parent / "fixtures" / "engine" / "read-parameters-2026-12-08"
PROV = Provenance(source_type="measured", reference="x")


def _cpf(permeability: ParameterRecord) -> str:
    return CPF(compound="Example-A", parameters=(
        ParameterRecord(id="phys.mw", value=300.0, unit="g/mol", status=ParameterStatus.FIXED, provenance=PROV),
        permeability,
    )).model_dump_json()


def _manifest(file: Path, status: str = "SUCCEEDED") -> EngineManifest:
    return EngineManifest(job_id="j", status=status, engine_id="pksim", image_digest="", started_at="", finished_at="",
                          inputs={}, outputs=[OutputFile(name="out/parameters.json", uri=file.as_uri(), sha256="", size_bytes=0)],
                          warnings=[], engine_info={}, stderr_tail="")


CALCULATED = ParameterRecord(id="perm.intestinal", unit="cm/min", status=ParameterStatus.DERIVED,
                             provenance=Provenance(source_type="calculated", reference="PK-Sim"))


def _uri(tmp_path: Path, text: str) -> str:
    file = tmp_path / "cpf.json"
    file.write_text(text, encoding="utf-8")
    return file.as_uri()


def test_a_calculated_permeability_is_asked_for_by_the_path_pk_sim_answered(tmp_path):
    (asked,) = read_back_parameters(_uri(tmp_path, _cpf(CALCULATED)))
    assert asked == {"cpf_id": "perm.intestinal", "path": "Example-A|Specific intestinal permeability (transcellular)",
                     "unit": "cm/min", "basis": {"phys.mw": 300.0}}   # what it is calculated from, as the CPF holds it
    recorded = json.loads((RECORDED / "calculated.parameters.json").read_text(encoding="utf-8"))
    assert all(asked["path"] in values for values in recorded.values())   # the harvested path is the engine's


def test_a_permeability_of_ours_is_not_read_back(tmp_path):
    given = CALCULATED.model_copy(update={"value": 2e-4, "status": ParameterStatus.FIXED, "provenance": PROV})
    assert read_back_parameters(_uri(tmp_path, _cpf(given))) == [] and read_back_parameters("") == []
    assert read_back_parameters((tmp_path / "none.json").as_uri()) == []


def test_the_values_are_the_engines_own(tmp_path):
    asked = read_back_parameters(_uri(tmp_path, _cpf(CALCULATED)))
    calculated = read_back_values(_manifest(RECORDED / "calculated.parameters.json"), asked)["perm.intestinal"]
    assert calculated == {"value": 0.000175358461086914, "unit": "cm/min", "missing": [],
                          "simulations": {"IV": 0.000175358461086914, "PO": 0.000175358461086914},
                          "path": "Example-A|Specific intestinal permeability (transcellular)", "basis": {"phys.mw": 300.0}}
    given = read_back_values(_manifest(RECORDED / "given.parameters.json"), asked)["perm.intestinal"]
    assert (given["value"], given["unit"]) == (0.0002, "cm/min")      # the snapshot's 0.0002 cm/min, read back unchanged
    assert read_back_values(_manifest(RECORDED / "calculated.parameters.json", "FAILED"), asked) == {}
    assert read_back_values(None, asked) == {}


def test_a_value_the_engine_could_not_give_is_left_out(tmp_path):
    asked = read_back_parameters(_uri(tmp_path, _cpf(CALCULATED)))
    path = asked[0]["path"]
    odd = tmp_path / "parameters.json"
    odd.write_text(json.dumps({"IV": {path: {"value": None, "unit": "cm/min"}}, "PO": {path: {"value": "NaN", "unit": "cm/min"}}}),
                   encoding="utf-8")
    assert read_back_values(_manifest(odd), asked) == {}


def test_the_runner_keeps_the_value_on_the_campaign_record(tmp_path):
    from types import SimpleNamespace

    from modeler_contracts.runs import RoundContext
    from modeler_orchestrator.local_runner import CampaignArtifactWriter, LocalExecutor
    from modeler_storage.filestore import FileReadStore, FileWriteStore

    cpf = tmp_path / "cpf.json"
    cpf.write_text(_cpf(CALCULATED), encoding="utf-8")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    store = FileWriteStore(str(tmp_path / "read-root"))
    writer = CampaignArtifactWriter(store=store, tenant_id="t1", campaign_id="c-1", project="p1", compound="Example-A",
                                    question="q", model_risk="medium", budget_seconds=3600, stages=["S1"],
                                    engine={"kind": "pksim", "command": "bash docker_engine.sh"})
    ctx = RoundContext(campaign_id="c-1", tenant_id="t1", stage="S1", round_index=2, cpf_uri=cpf.as_uri(), cpf_sha256="",
                       pending_action=None)
    # an unreadable output is no reason for the round to fail: nothing is kept
    LocalExecutor._read_back(SimpleNamespace(writer=writer), ctx, _manifest(broken))
    assert writer.engine_values == {}
    LocalExecutor._read_back(SimpleNamespace(writer=writer), ctx, _manifest(RECORDED / "calculated.parameters.json"))
    writer.flush(current_stage="S1", status="RUNNING")
    (record,) = FileReadStore(str(tmp_path / "read-root")).list_campaigns("t1")
    kept = record["engineValues"]["perm.intestinal"]
    assert (kept["value"], kept["stage"], kept["round"], kept["engine"]) == (0.000175358461086914, "S1", 2, "pksim")
    # a resumed campaign keeps it
    again = CampaignArtifactWriter.from_campaign(store, "t1", record)
    assert again.engine_values == record["engineValues"]
