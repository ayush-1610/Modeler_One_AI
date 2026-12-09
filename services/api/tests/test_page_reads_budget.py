"""T35: the reads behind Inputs and Review & sign stay inside a time budget on a project-1-sized project (T3-S15: both
pages showed "Reading the page from the API" for over 30 s)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from modeler_api import project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.brief import empty_brief
from modeler_project.dataset_register import decide_dataset, propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series, new_dataset_id
from modeler_project.evidence import EvidenceItem, EvidenceState, SourceRef, SourceType, new_id
from modeler_project.evidence_register import decide, propose
from modeler_project.requirements import derive
from modeler_storage.filestore import FileWriteStore

pytestmark = pytest.mark.req("T-35")
H = {"Authorization": "Bearer t"}
BUDGET_SECONDS = 3.0
N_SOURCES = 1
N_STUDIES = 12
N_EXTRA = 150        # evidence a data room and a literature search add beyond the pathway's values


class FakeVerifier:
    def verify(self, token):
        return {"sub": "u1", "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": ["modeler-curator"]},
                "projects": ["*"], "acr": "loa2", "auth_time": int(time.time())}


@pytest.fixture
def project(tmp_path, api_settings):
    store = FileProjectStore(tmp_path / "projects")
    read_root = tmp_path / "read-root"
    api_settings(read_root=str(read_root), execution_backend="local")
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    FileWriteStore(str(read_root)).put_project("t1", {"id": "p1", "name": "P1", "compounds": ["Renaldrug"], "openQuestions": 0,
                                                       "risk": "medium", "questions": [], "pipeline": True})
    ws = Workspace(store, "t1", "p1")
    brief = empty_brief("Renaldrug", by="u1")
    b = ws.commit(ArtifactKind.BRIEF, "main", brief.to_content(), actor="u1", reason="start")
    ws.commit(ArtifactKind.REQUIREMENTS, "main", derive(brief).to_content(), derived_from=[b.ref], actor="u1", reason="derived")
    for target, value, unit, conditions in (("phys.mw", 225.2, "g/mol", {}), ("phys.logp", -1.56, None, {"type": "logP"}),
                                            ("bind.fu", 0.85, None, {}), ("phys.solubility.ref", 1.3, "mg/ml", {}),
                                            ("phys.pka", 2.3, None, {"type": "base"}), ("elim.renal.gfr_fraction", 1.0, None, {}),
                                            ("elim.hepatic.CYP3A4.clspec", 0.01, "l/µmol/min", {})):
        for n in range(N_SOURCES):
            source = SourceRef(title=f"Source {n}", year=2010 + n, locator=f"Table {n}")
            item = propose(ws, EvidenceItem(id=new_id(), target=target, value=value, unit=unit,
                                            conditions=conditions, source=source, source_type=SourceType.REGULATORY_REVIEW,
                                            quote=f"{target} {value}"), actor="u1")
            extra = {"value_pksim": value, "unit_pksim": unit} if target.endswith("clspec") else {}
            decide(ws, item.id, state=EvidenceState.ACCEPTED, reason="checked", by="u1", **extra)
    for k in range(N_EXTRA):
        item = propose(ws, EvidenceItem(id=new_id(), target="phys.solubility.ref" if k % 3 else "bind.fu", value=(1.3 + k * 0.001) if k % 3 else 0.5 + k * 0.001,
                                        unit="mg/ml" if k % 3 else None, conditions={},
                                        source=SourceRef(title=f"Paper {k}", year=2000 + k % 20, locator=f"Table {k}"),
                                        source_type=SourceType.PUBLICATION, quote=f"extra {k}"), actor="u1")
        decide(ws, item.id, state=EvidenceState.ACCEPTED if k % 2 else EvidenceState.PROPOSED, reason="checked", by="u1") \
            if k % 2 else None
    for k in range(N_STUDIES):
        ds = ObservedDataset(id=new_dataset_id(), kind="profile", origin=Origin.CLIENT, provider="CLIENT", time_unit="h",
                             unit="µmol/l", demographics_choice="healthy_adult_default",
                             study={"study_id": f"cl-{k}", "n": 12, "route": "iv_infusion", "dose_mg": 250,
                                    "infusion_time_min": 60, "formulation": "solution", "food_state": "fasted", "n_timepoints": 5},
                             series=(Series(times=(0.5, 1, 2, 4, 8), values=(20.0, 35.0, 21.0, 9.0, 2.0), n=12),))
        propose_dataset(ws, ds, actor="u1")
        decide_dataset(ws, ds.id, state=EvidenceState.ACCEPTED, reason="client report", by="u1")
    client = TestClient(app)
    assert client.post("/api/v1/projects/p1/inputs:assemble", headers=H).status_code == 200
    client.put("/api/v1/projects/p1/inputs/choices", headers=H,
               json={"kind": "process", "key": "elim.hepatic.CYP3A4", "value": "MetabolizationSpecific_FirstOrder",
                     "reason": "first-order specific clearance"})
    made = client.get("/api/v1/projects/p1/plan", headers=H)
    assert made.status_code == 200, made.text[:400]
    yield client
    app.dependency_overrides.clear()


READS = ("/api/v1/projects/p1/inputs", "/api/v1/projects/p1/plan/review", "/api/v1/projects/p1/steps",
         "/api/v1/projects/p1/client-data", "/api/v1/projects/p1/client-review", "/api/v1/projects/p1/plan")


@pytest.mark.parametrize("path", READS)
def test_the_reads_behind_inputs_and_review_stay_inside_the_budget(project, path):
    project.get(path, headers=H)                  # a first read may build what is stored; the budget is for every read
    started = time.perf_counter()
    response = project.get(path, headers=H)
    took = time.perf_counter() - started
    print(f"T35 {path}: {response.status_code} in {took:.2f} s")
    assert response.status_code == 200, response.text[:300]
    assert took < BUDGET_SECONDS, f"{path} took {took:.2f} s (budget {BUDGET_SECONDS} s)"

