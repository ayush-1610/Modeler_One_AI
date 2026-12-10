"""T67: GET /audit masks a blinded study's before and after, not only its reason (D-15). The History page hid them; the API
sent them as written. An event about a blinded study, or a file holding its values, has every digit of its reason, before
and after masked while the study is blinded, by the rule of the page it comes from (the delivery's for intake events, the
room's for the Data room's). The chain keeps every event as written: `chain_verifies` and `row_hash` are the stored
record's. Software test data (the made-up Exampleamide), never client data.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_intake import synthetic
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.model import Value
from modeler_project.dataroom.synthetic import delivery_zip, seed
from modeler_project.dataset_register import propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series
from modeler_project.documents import DocumentLibrary, document_id
from modeler_project.evidence import SourceRef

from . import test_delivery_api
from .test_dataroom_blinding_api import _room_read
from .test_delivery_api import LOOSE, Project, _sha

pytestmark = pytest.mark.req("T-47")
project = test_delivery_api.project      # the delivery tests' fixture: a project with blinding on, agents off
WHY = "CSR 230-23 table 14.2.1: 50 mg oral, 24 subjects, Cmax 41.2 ng/mL kept for external validation"
KEY = "study.n_completed[EX-01]"
OUTSIDE = "study.n_completed[EX-03]"        # a study the rule blinds that the room never read
SOLUBILITY = "substance.solubility_water"


def _digits(x: Any) -> bool:
    return any(ch.isdigit() for ch in json.dumps(x, ensure_ascii=False))


def _trail(p: Project) -> dict[str, Any]:
    got = p.get("audit", limit=2000)
    assert got.status_code == 200, got.text
    return got.json()["data"]


def _stored(p: Project) -> dict[int, Any]:
    """The project's events as the chain holds them, by seq."""
    return {r.event.seq: r for r in p.store.audit("t1").records()}


def _room_events(p: Project) -> tuple[DataRoomStore, str]:
    """The synthetic delivery read in the room, a value entered for EX-01 and for the substance, and EX-01's first
    decision decided, each with a reason quoting a number. Returns the room and the decision's id."""
    _room_read(p, ("delivery.zip", delivery_zip()))
    room = DataRoomStore(p.ws)
    seed(room)
    view = p.client.get(f"{p.api}/dataroom", headers=test_delivery_api._auth("t")).json()["data"]
    decision = next(d for d in view["decisions"] if d["id"].endswith(":EX-01") and d["options"])
    room.enter(Value(key=KEY, label="subjects completed", value=6, unit="subjects"), by="u1",
               reason="CSR EX-01 table 10.1: 6 of 6 completed")
    room.enter(Value(key=SOLUBILITY, label="solubility in water", value=350.0, unit="mg/mL"), by="u1",
               reason="Solubility.tsv row 3: 350 mg/mL")
    room.enter(Value(key=OUTSIDE, label="subjects completed", value=8, unit="subjects"), by="u1",
               reason="CSR EX-03 table 10.1: 8 of 8 completed")
    room.withdraw(KEY, by="u1", reason="entered twice; 6 stands in the CSR")
    room.decide(decision["id"], decision["options"][0]["id"], by="u1", reason="arm A, 100 mg fasted, 12 h sampling")
    return room, decision["id"]


def _blind_ex01(p: Project, study: str = "EX-01") -> None:
    """EX-01 kept for external validation: the delivery's rule blinds it (as `test_dataroom_blinding_api`)."""
    held = ObservedDataset(id=f"ds-{study.lower().replace('-', '')}ext", kind="profile", origin=Origin.CLIENT, extraction="TABLE",
                           purpose="external_validation", source=SourceRef(title=f"{study} concentrations.tsv"),
                           study={"study_id": study, "n": 6, "route": "oral", "dose_mg": 100.0, "formulation": "ir_tablet",
                                  "food_state": "fasted", "n_timepoints": 11},
                           series=(Series(times=(1.0, 2.0), values=(9.8, 16.9), n=6),))
    propose_dataset(p.ws, held, actor="u1")


@pytest.mark.req("T-47", "F-402")
def test_an_intake_event_about_a_blinded_study_has_its_before_and_after_masked_and_the_chain_verifies(project):
    p = project(blinding=True)
    p.deliver(synthetic.messy_workbook())
    path = p.subject("230-23")
    for field, value in (("route", "oral"), ("n", 24), ("intended_use", "external_validation")):
        assert p.post(f"{path}:enter", {"field": field, "value": value, "why": WHY}).status_code == 200
    other = p.subject("231-24")
    assert p.post(f"{other}:enter", {"field": "n", "value": 12, "why": "protocol 231-24, 12 subjects"}).status_code == 200

    trail, stored = _trail(p), _stored(p)
    assert trail["chain_verifies"] is True
    entries = [e for e in trail["events"] if e["action"] == "intake.entry"]
    blinded = [e for e in entries if e["reason"] != "protocol 231-24, 12 subjects"]
    assert len(blinded) == 3
    for e in blinded:                    # the reason, before and after: no digit left; the chain's own hash as stored
        assert not _digits([e["reason"], e["before"], e["after"]]), e
        assert _digits(stored[e["seq"]].event.after)
        assert e["row_hash"] == stored[e["seq"]].row_hash
    assert all("41.2" not in json.dumps(e) for e in trail["events"])
    # another study's event is as written
    (said,) = [e for e in entries if e["reason"] == "protocol 231-24, 12 subjects"]
    assert said["after"] == stored[said["seq"]].event.after and _digits(said["after"])


@pytest.mark.req("T-47", "F-402")
def test_a_room_event_about_a_blinded_study_has_its_before_and_after_masked_and_the_chain_verifies(project):
    p = project(blinding=True)
    _, decision = _room_events(p)
    _blind_ex01(p)
    _blind_ex01(p, "EX-03")

    trail, stored = _trail(p), _stored(p)
    assert trail["chain_verifies"] is True
    room = {(e["action"], e["resource_id"].split("/", 1)[1]): e for e in trail["events"] if e["resource_type"] == "dataroom"}
    entered, withdrawn = room[("dataroom.enter", KEY)], room[("dataroom.withdraw", KEY)]
    decided = room[("dataroom.decide", decision)]
    assert entered["after"] == {"value": "•.•", "unit": "subjects"}
    assert withdrawn["before"] == {"value": "•.•", "unit": "subjects"} and withdrawn["after"] is None
    for e in (entered, withdrawn, decided):
        assert not _digits([e["reason"], e["before"], e["after"]]), e
        assert e["row_hash"] == stored[e["seq"]].row_hash
    assert stored[entered["seq"]].event.after == {"value": 6.0, "unit": "subjects"}       # the chain holds it as written
    assert decided["reason"] == "arm A, ••• mg fasted, •• h sampling"
    outside = room[("dataroom.enter", OUTSIDE)]            # blinded by the rule, never read in the room: masked too
    assert outside["after"] == {"value": "•.•", "unit": "subjects"} and not _digits(outside["reason"])
    # the blinded study's dataset events: masked as its values are (`deps.redact`'s rule)
    datasets = [e for e in trail["events"] if e["resource_type"] == "dataset"]
    assert datasets and all(not _digits([e["before"], e["after"], e["reason"]]) for e in datasets)
    assert all(_digits(stored[e["seq"]].event.after) for e in datasets)
    # a value of a study that is not blinded is as written
    solubility = room[("dataroom.enter", SOLUBILITY)]
    assert solubility["after"] == {"value": 350.0, "unit": "mg/mL"}
    assert solubility["reason"] == "Solubility.tsv row 3: 350 mg/mL"


@pytest.mark.req("T-47")
def test_an_unblinded_projects_audit_events_are_as_written(project):
    p = project(blinding=True)
    _room_events(p)                                               # nothing blinded: EX-01 is not kept for validation
    p.deliver(synthetic.messy_workbook())
    assert p.post(f"{p.subject('230-23')}:enter", {"field": "n", "value": 24, "why": WHY}).status_code == 200

    trail, stored = _trail(p), _stored(p)
    assert trail["chain_verifies"] is True
    assert {e["resource_type"] for e in trail["events"]} >= {"dataroom", "intake"}
    for e in trail["events"]:
        r = stored[e["seq"]]
        assert (e["before"], e["after"], e["reason"], e["row_hash"]) == (r.event.before, r.event.after, r.event.reason,
                                                                          r.row_hash)


@pytest.mark.req("T-47", "F-402")
def test_a_document_event_on_a_file_holding_a_blinded_studys_values_is_masked(project):
    p = project(blinding=True)
    workbook, report = synthetic.messy_workbook(), synthetic.pdf_report(unruled_table=False)
    p.deliver(workbook, report, ("loose-profile.csv", LOOSE))
    sha, other = _sha(report.data), _sha(LOOSE)
    library = DocumentLibrary(p.ws)
    library.withdraw(sha, by="u1", reason="superseded by the 14 May 2025 issue, table 14.2.2")
    library.withdraw(other, by="u1", reason="superseded by the 14 May 2025 issue")
    for label in ("231-24", "230-25"):           # kept for external validation: the delivery blinds them and the report
        assert p.post(f"{p.subject(label)}:enter", {"field": "intended_use", "value": "external_validation",
                                                     "why": "kept for validation"}).status_code == 200
    listed = {d["sha256"]: d for d in p.get("documents").json()["data"]["documents"]}
    assert listed[sha]["blinded"] is True

    trail, stored = _trail(p), _stored(p)
    assert trail["chain_verifies"] is True
    withdrawn = {e["resource_id"].split("/", 1)[1]: e for e in trail["events"] if e["action"] == "document.withdraw"}
    held = withdrawn[document_id(sha)]
    assert not _digits([held["reason"], held["before"], held["after"]]) and _digits(stored[held["seq"]].event.after)
    assert held["row_hash"] == stored[held["seq"]].row_hash
    assert listed[other]["blinded"] is False                # a file holding no blinded study's values: as written
    kept = withdrawn[document_id(other)]
    assert (kept["reason"], kept["after"]) == ("superseded by the 14 May 2025 issue", stored[kept["seq"]].event.after)


@pytest.mark.req("T-47", "F-402")
def test_a_room_event_about_a_study_the_delivery_blinds_is_masked_when_the_room_withholds_nothing(project):
    """230-23 is blinded by the delivery's rule only (not on the project's list, never read in the room): the room's own
    rule withholds nothing, and its value entered in the room is still masked by the project's rule."""
    p = project(blinding=True)
    _room_events(p)
    p.deliver(synthetic.messy_workbook())
    assert p.post(f"{p.subject('230-23')}:enter", {"field": "intended_use", "value": "external_validation",
                                                    "why": "kept for validation"}).status_code == 200
    key = "study.n_completed[230-23]"
    DataRoomStore(p.ws).enter(Value(key=key, label="subjects completed", value=24, unit="subjects"), by="u1",
                              reason="CSR 230-23 table 10.1: 24 of 24 completed")

    trail = _trail(p)
    room = {(e["action"], e["resource_id"].split("/", 1)[1]): e for e in trail["events"] if e["resource_type"] == "dataroom"}
    blinded = room[("dataroom.enter", key)]
    assert blinded["after"] == {"value": "••.•", "unit": "subjects"} and not _digits(blinded["reason"])
    assert room[("dataroom.enter", KEY)]["after"] == {"value": 6.0, "unit": "subjects"}        # EX-01 is not blinded
    assert trail["chain_verifies"] is True
