"""T47: D-15 in the Data room (T18 audit §9.2.10). A report the delivery blinds is withheld in the room as on Inputs: its
room file, pages, parts and original are refused with why (409 BLINDED, naming the study), the room lists it as blinded
with why, and no value of a blinded study shows in `GET /dataroom` or `GET /slots`. One rule (`deps.blinded_sources`);
a file first read in the room and blinded later follows on the next read. Software test data (the made-up
Exampleamide), never client data.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest

from modeler_intake import synthetic
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.synthetic import delivery_zip, seed
from modeler_project.dataset_register import propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series
from modeler_project.evidence import SourceRef
from modeler_storage.filestore import FileWriteStore

from . import test_delivery_api
from .test_delivery_api import Project, _auth, _sha

pytestmark = pytest.mark.req("T-47")
project = test_delivery_api.project      # the delivery tests' fixture: a project with blinding on, agents off
H = _auth("t")
WHY = "CSR table 14.2.2: Cmax 35.6 ng/mL in 6 subjects, kept for external validation"
MW = "compound.molecular_weight"


def _room_read(p: Project, *files: tuple[str, bytes]) -> None:
    """The files uploaded to the room and read (agents off)."""
    room = f"{p.api}/dataroom"
    up = p.client.post(f"{room}/uploads", headers=H, files=[("files", (n, d, "application/octet-stream")) for n, d in files])
    assert up.status_code == 201, up.text
    assert p.client.post(f"{room}/run", headers=H, json={}).status_code == 202
    for _ in range(600):
        if p.client.get(f"{room}/run", headers=H).json()["data"]["state"] != "running":
            return
        time.sleep(0.1)
    raise AssertionError("the room's run did not finish")


def _refused(p: Project, sha: str, *, parts: list[str] | None = None, pages: int = 1) -> None:
    room = f"{p.api}/dataroom/files/{sha}"
    paths = [room, *(f"{room}/pages/{n}.png" for n in range(1, pages + 1)), *(f"{room}/parts/{x}" for x in parts or ["p1"])]
    for path in paths:
        got = p.client.get(path, headers=H)
        assert got.status_code == 409, (path, got.status_code)
        assert got.json()["detail"]["code"] == "BLINDED"
        assert not got.content.startswith(b"\x89PNG")


def _strings(x: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(v, f"{path}/{k}")
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v, f"{path}[]")
    elif isinstance(x, str):
        yield path, x


@pytest.mark.req("T-47", "F-402")
def test_a_report_the_delivery_blinds_is_refused_in_the_room_and_listed_as_blinded_with_why(project):
    p = project(blinding=True)
    workbook, report = synthetic.messy_workbook(), synthetic.pdf_report(unruled_table=False)
    p.deliver(workbook, report)
    _room_read(p, (report.name, report.data))
    sha = _sha(report.data)
    info = p.client.get(f"{p.api}/dataroom/files/{sha}", headers=H)
    assert info.status_code == 200                                  # not blinded yet: served
    pages = len(info.json()["data"]["pages"])
    assert pages >= 1

    for label in ("231-24", "230-25"):           # entered for external validation on their cards: the delivery blinds them
        entered = p.post(f"{p.subject(label)}:enter", {"field": "intended_use", "value": "external_validation", "why": WHY})
        assert entered.status_code == 200, entered.text
    listed = {d["sha256"]: d for d in p.get("documents").json()["data"]["documents"]}
    assert (listed[sha]["blinded"], listed[sha]["blinded_by"]) == (True, ["230-25"])      # Inputs withholds it

    # the room follows on the next read: every page, the parts and the original refused, with why
    _refused(p, sha, pages=pages)
    detail = p.client.get(f"{p.api}/dataroom/files/{sha}/pages/1.png", headers=H).json()["detail"]
    assert detail["blinded_by"] == ["230-25"] and "230-25" in detail["message"] and "MAP is signed" in detail["message"]
    assert p.get(f"documents/{sha}/raw").status_code == 409
    room = p.client.get(f"{p.api}/dataroom", headers=H).json()["data"]
    row = next(f for f in room["files"] if f["sha256"] == sha)
    assert (row["blinded"], row["blinded_by"]) == (True, ["230-25"])
    assert {w["study"] for w in room["withheld"]} >= {"230-25"}
    line = next(w for w in room["withheld"] if w["study"] == "230-25")
    assert line["why"] and report.name in line["files"][0]
    # no value of either study in the room or the slots
    for path, text in _strings(room):
        if "231-24" in text or "230-25" in text:
            assert path.startswith(("/files[]/blinded_by", "/withheld[]")), (path, text)
    slots = p.get("slots")
    assert slots.status_code == 200
    assert "231-24" not in slots.text and "230-25" not in slots.text

    # blinding off (the project's setting, as a reviewer records it): served again on the next read
    record = {"id": "p1", "name": "P1", "compounds": [synthetic.DRUG], "openQuestions": 0, "risk": "medium", "questions": [],
              "pipeline": True, "blinding": {"on": False, "reason": "not blinded"}}
    FileWriteStore(str(p.store.root)).put_project("t1", record)
    assert p.client.get(f"{p.api}/dataroom/files/{sha}", headers=H).status_code == 200


@pytest.mark.req("T-47", "F-402")
def test_a_study_on_the_blinding_list_leaves_the_room_and_the_slot_review_with_why(project):
    """The room's own study (EX-01, read from the synthetic delivery) put on the project's blinding list: its files are
    withheld whole, none of its values, quotes, decisions or checks show, a candidate read from its synopsis is not shown
    or taken, and each blinded study has one line saying why."""
    p = project(blinding=True)
    _room_read(p, ("delivery.zip", delivery_zip()))
    room = DataRoomStore(p.ws)
    seed(room)
    synopsis = next(f for f in room.files() if f.name == "EX-01 synopsis.pdf")
    room.put_slot_candidates("compound", [
        {"slot_id": MW, "value": 412.5, "unit": "g/mol", "quote": "molecular weight 412.5 g/mol (free base)",
         "file": synopsis.path, "page": "1", "reason": "the synopsis states 412.5 g/mol"}], agent={"model": "recorded", "label": "recorded", "prompt": "slots-compound-1", "by": "u1"})
    before = p.client.get(f"{p.api}/dataroom", headers=H).json()["data"]
    assert [s["study_id"] for s in before["studies"]] == ["EX-01"] and before["withheld"] == []
    review = next(r for r in p.get("slots").json()["data"]["slots"] if r["slot_id"] == MW)["review"]
    assert [o["id"] for o in review["options"]] == ["file"]

    held = ObservedDataset(id="ds-ex01ext", kind="profile", origin=Origin.CLIENT, extraction="TABLE",
                           purpose="external_validation", source=SourceRef(title="EX-01 concentrations.tsv"),
                           study={"study_id": "EX-01", "n": 6, "route": "oral", "dose_mg": 100.0, "formulation": "ir_tablet",
                                  "food_state": "fasted", "n_timepoints": 11},
                           series=(Series(times=(1.0, 2.0), values=(9.8, 16.9), n=6),))
    propose_dataset(p.ws, held, actor="u1")

    after = p.client.get(f"{p.api}/dataroom", headers=H).json()["data"]
    assert after["studies"] == [] and after["dose_card"] is None
    (line,) = after["withheld"]
    assert line["study"] == "EX-01" and "external validation" in line["why"]
    blinded = {f["sha256"] for f in after["files"] if f["blinded"]}
    by_name = {f["name"]: f for f in after["files"]}
    for name in ("EX-01 synopsis.pdf", "EX-01 concentrations.tsv", "EX-01 PK parameters.tsv", "EX-01 demographics.tsv"):
        assert by_name[name]["blinded"] and by_name[name]["blinded_by"] == ["EX-01"]
    assert not by_name["Solubility.tsv"]["blinded"]
    # nothing rests on a withheld file, at any depth, and nothing names the study but its plan rows (metadata, D-15)
    for path, text in _strings(after):
        if path.endswith("/sha256") and not path.startswith("/files[]"):
            assert text not in blinded, path
        if "EX-01" in text:
            assert path.startswith(("/files[]", "/withheld[]", "/plan[]", "/made_by[]", "/requirements/items[]/searched",
                                    "/requirements/items[]/coverage_text")), (path, text)
    assert not any(d["id"].endswith(":EX-01") for d in after["decisions"])
    assert after["dissolution"] and after["solubility"]            # the other files' values stay

    _refused(p, synopsis.sha256)
    review = next(r for r in p.get("slots").json()["data"]["slots"] if r["slot_id"] == MW)["review"]
    assert review["options"] == [] and review["suggested"] is None
    assert "412.5" not in str(review) and "MAP is signed" in review["reason"]    # nor the words about the value
    assert any("EX-01" in f and "MAP is signed" in f for f in review["flags"])
    chosen = p.client.post(f"{p.api}/slots/{MW}/choose", headers=H, json={"option": "file", "reason": ""})
    assert chosen.status_code == 409 and chosen.json()["detail"]["code"] == "BLINDED"
    preview = p.client.get(f"{p.api}/dataroom/publication", headers=H)
    assert preview.status_code == 200
    lines = preview.json()["data"]["blocked"] + preview.json()["data"]["notes"]
    said = [line.replace("(D-15)", "") for line in lines]       # the D-15 line's own name aside
    assert lines and not any(ch.isdigit() for line in said for ch in line)   # written from the whole room: masked
    assert not any("EX-01" in line for line in lines)
    assert preview.json()["data"]["datasets"] == []            # a blinded study's arms are not sent (T52)
    # the send refused (the question is not confirmed, decisions are open): its 409 says none of the study's words
    sent = p.client.post(f"{p.api}/dataroom/publish", headers=H, json={"reason": "a check"})
    assert sent.status_code == 409 and sent.json()["detail"]["code"] == "NOT_READY"
    body = sent.text
    message = sent.json()["detail"]["message"].replace("(D-15)", "")
    assert "EX-01" not in body and not any(ch.isdigit() for ch in message)
    for quote in ("Each subject received 100 mg", "412.5", "fasted", "arm A", "arm B"):
        assert quote not in body, quote
