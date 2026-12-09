"""T47: D-15 in the Data room, by the one rule Inputs follows (`deps.blinded_sources`). A study of the synthetic delivery
(the made-up Exampleamide, `modeler_project.dataroom.synthetic`; never client data) is entered for external validation
after its files were uploaded to the room: the report that holds it is then refused whole in the room (file, pages,
parts), listed as blinded with why, and no value of the study shows in `GET /dataroom` or `GET /slots`.
"""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from modeler_api import deps, project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import FileProjectStore, Workspace
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.synthetic import FOLDER, delivery_zip, seed
from modeler_project.dataset_register import propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series, new_dataset_id
from modeler_project.evidence import SourceRef

pytestmark = pytest.mark.req("T-47")
H = {"Authorization": "Bearer t"}
API = "/api/v1/projects/p1/dataroom"
SYNOPSIS = f"{FOLDER}/Clinical/EX-01 synopsis.pdf"
CONCENTRATIONS = f"{FOLDER}/Clinical/EX-01 concentrations.tsv"
# the study's values as the synopsis and the concentrations file state them (synthetic)
QUOTES = ("Each subject received 100 mg", "LLOQ 0.5 ng/mL", "after an overnight fast")


class FakeVerifier:
    def verify(self, token):
        return {"sub": "u1", "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": ["modeler-curator"]},
                "projects": ["*"], "acr": "loa2", "auth_time": int(time.time())}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    store = FileProjectStore(tmp_path)
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    yield TestClient(app), store, monkeypatch
    app.dependency_overrides.clear()


def _read(c: TestClient) -> None:
    up = c.post(f"{API}/uploads", headers=H, files=[("files", ("delivery.zip", delivery_zip(), "application/zip"))])
    assert up.status_code == 201, up.text
    assert c.post(f"{API}/run", headers=H, json={}).status_code == 202
    for _ in range(600):
        if c.get(f"{API}/run", headers=H).json()["data"]["state"] != "running":
            return
        time.sleep(0.1)
    raise AssertionError("the run did not finish")


def _blind_ex01(store, monkeypatch, sha: str) -> None:
    """Blinding on (the MIDD lead's choice on the project record) and a dataset of EX-01, read from the synopsis, entered
    for external validation: the project's blinding list then holds EX-01 and the synopsis (D-15)."""
    monkeypatch.setattr(deps, "project_record", lambda ws: {"blinding": {"on": True, "reason": "ICH M15 §4.1", "by": "u1"}})
    propose_dataset(Workspace(store, "t1", "p1"), ObservedDataset(
        id=new_dataset_id(), kind="profile", origin=Origin.CLIENT, provider="CLIENT", purpose="external_validation",
        study={"study_id": "EX-01", "n": 8, "route": "oral", "dose_mg": 100, "formulation": "ir_tablet", "food_state": "fasted",
               "n_timepoints": 3},
        source=SourceRef(doc_sha256=sha, page=1, locator="p1"),
        series=(Series(name="A", statistic="arithmetic_mean", times=(1, 2, 4), values=(12.5, 30.1, 18.2)),)), actor="u1")


def _shas(room: dict) -> dict[str, str]:
    return {f["path"]: f["sha256"] for f in room["files"]}


def test_a_report_blinded_after_it_was_uploaded_is_refused_whole_in_the_room_and_none_of_its_studys_values_show(setup):
    c, store, monkeypatch = setup
    _read(c)
    seed(DataRoomStore(Workspace(store, "t1", "p1")))
    room = c.get(API, headers=H).json()["data"]
    shas = _shas(room)
    syn, conc = shas[SYNOPSIS], shas[CONCENTRATIONS]
    # before: the study, its quotes and its report are shown
    assert [s["study_id"] for s in room["studies"]] == ["EX-01"]
    assert all(q in json.dumps(room) for q in QUOTES)
    assert c.get(f"{API}/files/{syn}", headers=H).status_code == 200

    _blind_ex01(store, monkeypatch, syn)

    # the report (the blinding list's file) and the study's concentrations (the room read EX-01's values from it): refused,
    # with why, and no bytes
    for sha in (syn, conc):
        for route in (f"files/{sha}", f"files/{sha}/pages/1.png", f"files/{sha}/parts/p1"):
            got = c.get(f"{API}/{route}", headers=H)
            assert got.status_code == 409, (route, got.status_code)
            detail = got.json()["detail"]
            assert detail["code"] == "BLINDED" and detail["blinded_by"] == ["EX-01"] and "MAP is signed" in detail["message"]
    # another file is still served
    assert c.get(f"{API}/files/{shas[f'{FOLDER}/In vitro/Solubility.tsv']}", headers=H).status_code == 200

    room = c.get(API, headers=H).json()["data"]
    files = {f["path"]: f for f in room["files"]}
    assert files[SYNOPSIS]["blinded"] and files[SYNOPSIS]["blinded_by"] == ["EX-01"]
    assert files[CONCENTRATIONS]["blinded"] and files[CONCENTRATIONS]["blinded_by"] == ["EX-01"]
    assert not files[f"{FOLDER}/In vitro/Solubility.tsv"]["blinded"]
    assert files[f"{FOLDER}/In vitro/Solubility.tsv"]["blinded_by"] == []
    # no value of the study, no chip into a withheld file, anywhere in the room
    assert room["studies"] == [] and room["other_analytes"] == []
    text = json.dumps({k: v for k, v in room.items() if k != "files"})
    assert not any(q in text for q in QUOTES)
    assert syn not in text and conc not in text
    assert not any(SYNOPSIS == ch for ch in _chip_files(room))
    # what is left out, and why, is said once
    (line,) = [p for p in room["problems"] if p["code"] == "BLINDED"]
    assert "EX-01" in line["message"] and "MAP is signed" in line["message"] and "external validation" in line["message"]
    # the layout's references stay consistent with what is left
    problems = len(room["problems"])
    for group in room["layout"]:
        for section in group["sections"]:
            assert all(0 <= i < problems for i in section["checks"])
    decisions = {d["id"] for d in room["decisions"]}
    assert all(d in decisions for g in room["layout"] for s in g["sections"] for d in s["decisions"])


def test_the_slot_review_leaves_out_a_withheld_files_candidate_and_the_studys_records(setup):
    c, store, monkeypatch = setup
    _read(c)
    ws = Workspace(store, "t1", "p1")
    room = DataRoomStore(ws)
    seed(room)
    syn = _shas(c.get(API, headers=H).json()["data"])[SYNOPSIS]
    room.put_slot_candidates("administration", [
        {"slot_id": "administration.route", "value": "oral", "unit": "", "quote": "Route: oral.", "file": SYNOPSIS,
         "page": "1", "reason": "the synopsis states it"}], agent={"agent": "A11", "model": "recorded", "prompt": "t"})
    before = next(r for r in c.get("/api/v1/projects/p1/slots", headers=H).json()["data"]["slots"]
                  if r["slot_id"] == "administration.route")
    assert before["review"]["options"][0]["quote"] == "Route: oral."

    _blind_ex01(store, monkeypatch, syn)
    page = c.get("/api/v1/projects/p1/slots", headers=H).json()["data"]
    row = next(r for r in page["slots"] if r["slot_id"] == "administration.route")
    assert row["review"]["options"] == [] and row["review"]["suggested"] is None
    assert "withheld" in row["review"]["reason"] and "EX-01" in row["review"]["reason"]
    assert "Route: oral." not in json.dumps(page) and SYNOPSIS not in json.dumps(page)


def _chip_files(node) -> list[str]:
    if isinstance(node, dict):
        out = [node["file"]] if {"file", "part", "line"} <= node.keys() else []
        return out + [f for v in node.values() for f in _chip_files(v)]
    if isinstance(node, list):
        return [f for v in node for f in _chip_files(v)]
    return []


def test_a_withheld_candidate_cannot_be_taken_and_the_send_lists_a_withheld_value_as_withheld(setup):
    c, store, monkeypatch = setup
    _read(c)
    ws = Workspace(store, "t1", "p1")
    room = DataRoomStore(ws)
    seed(room)
    syn = _shas(c.get(API, headers=H).json()["data"])[SYNOPSIS]
    room.put_slot_candidates("administration", [
        {"slot_id": "administration.route", "value": "oral", "unit": "", "quote": "Route: oral.", "file": SYNOPSIS,
         "page": "1", "reason": "the synopsis states it"}], agent={"agent": "A11", "model": "recorded", "prompt": "t"})
    _blind_ex01(store, monkeypatch, syn)
    taken = c.post("/api/v1/projects/p1/slots/administration.route/choose", headers=H, json={"option": "file"})
    assert taken.status_code == 409 and taken.json()["detail"]["code"] == "BLINDED"
    # the send's preview: each item it holds is listed, the withheld study's with its value said withheld
    pub = c.get(f"{API}/publication", headers=H).json()["data"]
    text = json.dumps(pub)
    assert not any(q in text for q in QUOTES)
    assert all(d["value"] == "withheld until the MAP is signed (D-15)" for d in pub["datasets"] if d["target"] == "EX-01")
