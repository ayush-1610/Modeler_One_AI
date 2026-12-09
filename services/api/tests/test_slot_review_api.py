"""T17: the room as the review queue. Each slot a slot agent filled shows the verifier's outcome (matched / differs with
both values and sources / not found); the person accepts the suggested value or picks one of two, and that choice goes
to the CPF as theirs. Software test data (the made-up Exampleamide), a scripted public lookup: no AI model, no network."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from modeler_agents.slots.verify import LookupUnavailable, PublicValue
from modeler_api import agent_jobs, project_api, slots_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import ArtifactKind, FileProjectStore, Workspace, evidence_register
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.evidence import EvidenceItem, EvidenceState, SourceRef, SourceType
from modeler_project.inputs import current_cpf

pytestmark = pytest.mark.req("T-41")
H = {"Authorization": "Bearer t"}
MW, FU, LOGP = "compound.molecular_weight", "compound.fraction_unbound", "compound.lipophilicity"
_AGENT = {"model": "recorded", "label": "recorded", "prompt": "slots-compound-1", "by": "u1"}


class FakeVerifier:
    sub = "u1"

    def verify(self, token):
        return {"sub": self.sub, "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": ["modeler-curator"]},
                "projects": ["*"], "acr": "loa2", "auth_time": int(time.time())}


def _lookup(slot, compound):
    assert compound == "Exampleamide"
    if slot.id == MW:
        return [PublicValue(value=310.4, unit="g/mol", source="PubChem CID 999", url="https://pubchem.ncbi.nlm.nih.gov/compound/999",
                            quote="Molecular Weight 310.4 g/mol")]
    if slot.id == FU:
        return [PublicValue(value=0.62, unit="", source="Doe 2010", doi="10.1000/doe.2010", quote="fu was 0.62")]
    if slot.id == LOGP:
        raise LookupUnavailable("lookup unavailable: no model is configured for the public lookup")
    return []


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = FileProjectStore(tmp_path)
    monkeypatch.setenv("MODELER_READ_ROOT", str(tmp_path))
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    monkeypatch.setattr(agent_jobs, "slot_lookup", lambda ws: _lookup)
    from modeler_api.config import reload_settings

    reload_settings()
    app.dependency_overrides[get_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    yield TestClient(app), store
    app.dependency_overrides.clear()
    reload_settings()


def _project(c: TestClient, store: FileProjectStore) -> tuple[str, Workspace]:
    started = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false",
                                                                    "context": "An oral tablet for a client."})
    assert started.status_code == 201, started.text
    pid = started.json()["data"]["project_id"]
    ws = Workspace(store, "t1", pid)
    DataRoomStore(ws).put_slot_candidates("compound", [
        {"slot_id": MW, "value": 300.0, "unit": "g/mol", "quote": "molecular weight 336.5 (hydrochloride); 300.0 as base",
         "file": "csr.pdf", "page": "3", "reason": "the CSR states it", "form": "base", "stated_value": 336.5,
         "stated_unit": "g/mol", "stated_form": "salt", "salt": "HCl", "factor": 0.8915},
        {"slot_id": FU, "value": 1.0, "unit": "", "quote": "fraction unbound 1.0", "file": "ib.pdf", "page": "12",
         "reason": "the IB states it"},
        {"slot_id": LOGP, "value": 1.2, "unit": "", "quote": "logP 1.2", "file": "ib.pdf", "page": "4", "reason": "IB"},
    ], agent=_AGENT)
    slots_api.run_verify(store, "t1", pid)          # the job's body, run here (the route starts it in the background)
    return pid, ws


def _row(c: TestClient, pid: str, slot_id: str) -> dict:
    body = c.get(f"/api/v1/projects/{pid}/slots", headers=H).json()
    return next(r for r in body["data"]["slots"] if r["slot_id"] == slot_id)


def _choose(c: TestClient, pid: str, slot_id: str, option: str, reason: str = ""):
    return c.post(f"/api/v1/projects/{pid}/slots/{slot_id}/choose", headers=H, json={"option": option, "reason": reason})


def _mw(ws: Workspace):
    cpf = current_cpf(ws)
    return next((p for p in cpf.parameters if p.id == "phys.mw"), None) if cpf else None


def test_each_row_shows_the_verifier_outcome_with_both_values_and_sources(client):
    c, store = client
    pid, ws = _project(c, store)
    mw = _row(c, pid, MW)["review"]
    assert mw["outcome"] == "differs" and mw["suggested"] == "file"
    file, public = mw["options"]
    assert (file["value"], file["source"], file["offered"]) == (300.0, "csr.pdf, 3", True)
    assert "336.5" in file["note"] and "HCl" in file["note"]           # the salt the file states, beside the base's value
    assert (public["value"], public["source"], public["url"], public["offered"]) == (
        310.4, "PubChem CID 999", "https://pubchem.ncbi.nlm.nih.gov/compound/999", True)
    assert _row(c, pid, LOGP)["review"]["outcome"] == "unavailable"
    # the candidates are inputs: verifying wrote nothing to the CPF
    assert _mw(ws) is None
    assert not [i for i in evidence_register.items(ws) if i.target == "phys.mw"]


def test_accepting_the_mw_candidate_stores_it_in_the_cpf_with_the_person_as_author(client):
    c, store = client
    pid, ws = _project(c, store)
    got = _choose(c, pid, MW, "file")
    assert got.status_code == 200, got.text
    record = _mw(ws)
    assert record is not None and record.value == pytest.approx(300.0)
    assert ws.latest(ArtifactKind.CPF, "main").created_by == "u1"
    item = next(i for i in evidence_register.items(ws) if i.target == "phys.mw" and i.state is EvidenceState.ACCEPTED)
    assert record.provenance.evidence.startswith(item.id)
    assert (item.proposed_by, item.decided_by, item.provider, item.source.title, item.source.page) == (
        "u1", "u1", "CLIENT", "csr.pdf", 3)
    review = next(r for r in got.json()["data"]["slots"] if r["slot_id"] == MW)["review"]
    assert (review["chosen"], review["chosen_by"]) == ("file", "u1")
    assert DataRoomStore(ws).decisions()["slot:" + MW]["by"] == "u1"


def test_picking_the_second_of_two_stores_that_one_and_needs_a_reason(client):
    c, store = client
    pid, ws = _project(c, store)
    assert _choose(c, pid, MW, "public-1").status_code == 422          # not the suggested one: say why
    assert _mw(ws) is None
    got = _choose(c, pid, MW, "public-1", "the CSR's base MW is a rounding of the salt's")
    assert got.status_code == 200, got.text
    assert _mw(ws).value == pytest.approx(310.4)
    item = next(i for i in evidence_register.items(ws) if i.target == "phys.mw" and i.state is EvidenceState.ACCEPTED)
    assert (item.source.url, item.source_type, item.decided_by) == (
        "https://pubchem.ncbi.nlm.nih.gov/compound/999", SourceType.DATABASE, "u1")
    # changing their mind: the file's value replaces it, the PubChem one is rejected as not chosen
    assert _choose(c, pid, MW, "file").status_code == 200
    assert _mw(ws).value == pytest.approx(300.0)
    rejected = next(i for i in evidence_register.items(ws) if i.id == item.id)
    assert rejected.state is EvidenceState.REJECTED and rejected.decision_reason.startswith("not chosen")


def test_the_clients_value_replaces_a_literature_value_already_in_the_cpf(client):
    # T3-S10: the CPF held the literature fu 0.62 where the file states 1.0; the review suggests the client's, and the
    # literature value is shown beside it, never kept in its place once the person accepts
    c, store = client
    pid, ws = _project(c, store)
    lit = EvidenceItem(id="ev-lit0000001", target="bind.fu", value=0.62, unit=None, source_type=SourceType.PUBLICATION,
                       source=SourceRef(title="Doe 2010"), quote="fu was 0.62", provider="LITERATURE")
    evidence_register.propose(ws, lit, actor="A2")
    evidence_register.decide(ws, lit.id, state=EvidenceState.ACCEPTED, reason="literature", by="u2", value_pksim=0.62)
    review = _row(c, pid, FU)["review"]
    assert review["suggested"] == "file" and [o["value"] for o in review["options"]] == [1.0, 0.62]
    assert _choose(c, pid, FU, "file").status_code == 200
    fu = next(p for p in current_cpf(ws).parameters if p.id == "bind.fu")
    assert fu.value == pytest.approx(1.0)
    assert next(i for i in evidence_register.items(ws) if i.id == lit.id).state is EvidenceState.REJECTED


def test_a_choice_the_review_does_not_offer_is_refused(client):
    c, store = client
    pid, _ws = _project(c, store)
    assert _choose(c, pid, MW, "public-7").status_code == 422
    assert _choose(c, pid, "compound.intestinal_permeability", "file").status_code == 404


def test_verify_route_needs_candidates(client):
    c, _store = client
    started = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false",
                                                                    "context": "An oral tablet for a client."})
    pid = started.json()["data"]["project_id"]
    assert c.post(f"/api/v1/projects/{pid}/slots:verify", headers=H).status_code == 409


def test_a_choice_follows_its_value_when_a_new_check_reorders_the_public_values(client):
    c, store = client
    pid, ws = _project(c, store)
    assert _choose(c, pid, MW, "public-1", "checked against the original source").status_code == 200
    room = DataRoomStore(ws)
    held = room.slot_verdicts("compound")
    mw = next(v for v in held["verdicts"] if v["slot_id"] == MW)
    other = {**mw["public"][0], "value": 299.0, "source": "Other record", "url": "", "quote": ""}
    mw["public"] = [other, mw["public"][0]]             # the new check lists another value first
    room.put_slot_verdicts("compound", held["verdicts"], compound="Exampleamide", candidates_at=held["candidates_at"])
    review = _row(c, pid, MW)["review"]
    assert review["chosen"] == "public-2" and review["chosen_by"] == "u1"
    # rejected since on Inputs: no longer shown as chosen
    item = next(i for i in evidence_register.items(ws) if i.target == "phys.mw" and i.state is EvidenceState.ACCEPTED)
    evidence_register.decide(ws, item.id, state=EvidenceState.REJECTED, reason="corrected on Inputs", by="u2")
    assert _row(c, pid, MW)["review"]["chosen"] is None


def test_a_value_code_cannot_convert_is_refused_before_anything_is_written(client):
    c, store = client
    pid, ws = _project(c, store)
    room = DataRoomStore(ws)
    held = room.slot_verdicts("compound")
    mw = next(v for v in held["verdicts"] if v["slot_id"] == MW)
    mw["public"][0] = {**mw["public"][0], "unit": "furlongs"}
    room.put_slot_verdicts("compound", held["verdicts"], compound="Exampleamide", candidates_at=held["candidates_at"])
    got = _choose(c, pid, MW, "public-1", "checked against the original source")
    assert got.status_code == 422 and "cannot be converted" in got.json()["detail"]
    assert "slot:" + MW not in room.decisions() and not [i for i in evidence_register.items(ws) if i.target == "phys.mw"]


def test_an_administration_candidate_is_reviewed_and_accepted_as_the_persons_room_decision(client):
    # T43: every block is reviewed; a study slot's choice is the person's room decision (the CPF holds compound values)
    c, store = client
    pid, ws = _project(c, store)
    DataRoomStore(ws).put_slot_candidates("administration", [
        {"slot_id": "administration.route", "value": "oral", "unit": "", "quote": "a single oral dose", "file": "csr.pdf",
         "page": "4", "reason": "the CSR states it"}], agent=_AGENT)
    review = _row(c, pid, "administration.route")["review"]
    assert review["lands"] == "decision" and review["settle_here"] and review["suggested"] == "file"
    cpf_before = current_cpf(ws)
    got = _choose(c, pid, "administration.route", "file")
    assert got.status_code == 200, got.text
    row = next(r for r in got.json()["data"]["slots"] if r["slot_id"] == "administration.route")["review"]
    assert row["chosen"] == "file" and row["chosen_by"] == "u1" and row["study"] == [] and not row["study_differs"]
    assert DataRoomStore(ws).decisions()["slot:administration.route"]["by"] == "u1"
    assert current_cpf(ws) == cpf_before                         # nothing written to the CPF
    assert _choose(c, pid, "administration.route", "study").status_code == 422     # keeping the record needs a reason
    nothing = _choose(c, pid, "administration.route", "study", "the CSR's arms are as sent")
    assert nothing.status_code == 422 and "nothing to keep" in nothing.text     # no study record differs here
