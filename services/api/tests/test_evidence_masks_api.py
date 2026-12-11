"""T72: a value cited from a client file blinded later is masked on read (UX-22; D-15). GET /evidence returned its value
and quote, and GET /inputs drew it on the Inputs value row, after the file's study was blinded. Now an evidence item whose
file is withheld has its value, its PK-Sim value, its quote and conversion left out and every digit of its text masked,
with `withheld: "withheld (blinded)"`, by the rule GET /audit masks with (`audit_masks`). Read-side only: the stored item
is unchanged and is shown as written once the study is no longer blinded. Software test data (the made-up
Exampleamide), never client data.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from modeler_project import ArtifactKind
from modeler_project.dataset_register import propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series
from modeler_project.documents import DocumentLibrary
from modeler_project.evidence import EvidenceItem, SourceRef
from modeler_storage.filestore import FileReadStore, FileWriteStore

from . import test_delivery_api
from .test_delivery_api import Project

pytestmark = pytest.mark.req("T-47")
project = test_delivery_api.project      # the delivery tests' fixture: a project with blinding on, agents off
REPORT = ("Synopsis of study 230-25. The partition coefficient of exampleamide (log P) was 2.7 in octanol/water.\n"
          "Twelve subjects were dosed.")
QUOTE = "The partition coefficient of exampleamide (log P) was 2.7 in octanol/water."
WITHHELD = "withheld (blinded)"


#: an ISO timestamp, as the API writes them (`created_at`, the envelope's `meta.timestamp`): its minutes and seconds are
#: numbers of their own ("21:45:01"), so they are taken out before a value is looked for (T92: the check below failed in
#: CI whenever a timestamp held :45, while the withheld value itself was masked)
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?")


def _says(text: str, value: str = "2.7") -> bool:
    """Whether an answer says the value as a number of its own (not inside a timestamp or an id)."""
    return re.search(rf"(?<![\d.]){re.escape(value)}(?![\d])", _TIMESTAMP.sub("", text)) is not None


def test_a_timestamp_is_not_read_as_a_value():
    """The helper's own check: a value inside a timestamp is not said; the same value as a number is."""
    assert not _says('{"meta":{"timestamp":"2026-12-11T21:45:01.241433+00:00"},"created_at":"2026-12-11T13:07:45Z"}', "45")
    assert _says('{"value":45.0,"meta":{"timestamp":"2026-12-11T21:45:01+00:00"}}', "45")
    assert _says('"flags":["needs_conversion: 45.0 looks like a percentage"]', "45")


def _digits(x: Any) -> bool:
    return any(ch.isdigit() for ch in json.dumps(x, ensure_ascii=False))


def _cited(p: Project) -> tuple[str, str]:
    """A made-up log P of 2.7 cited from the report's page 1 and accepted. Returns the report's sha256 and the item id."""
    sha = DocumentLibrary(p.ws).add_text(REPORT, "CSR 230-25.txt", role="client_report", by="u1").content["sha256"]
    body = {"req_id": "REQ-phys.logp", "target": "phys.logp", "value": 2.7, "unit": None, "source_type": "CLIENT_REPORT",
            "doc_sha256": sha, "page": 1, "quote": QUOTE, "note": "log P 2.7 at pH 7.4", "conditions": {"pH": "7.4"}}
    added = p.post("evidence", body)
    assert added.status_code == 201, added.text
    eid = added.json()["data"]["id"]
    assert p.post(f"evidence/{eid}:decide", {"state": "ACCEPTED", "reason": "the CSR states 2.7"}).status_code == 200
    return sha, eid


def _blind(p: Project, sha: str) -> None:
    """Study 230-25 kept for external validation, its dataset read from the report: the report is withheld whole."""
    held = ObservedDataset(id="ds-23025ext", kind="profile", origin=Origin.CLIENT, extraction="TABLE",
                           purpose="external_validation", source=SourceRef(title="CSR 230-25.txt", doc_sha256=sha, page=1),
                           study={"study_id": "230-25", "n": 12, "route": "oral", "dose_mg": 100.0, "formulation": "ir_tablet",
                                  "food_state": "fasted", "n_timepoints": 11},
                           series=(Series(times=(1.0, 2.0), values=(9.8, 16.9), n=12),))
    propose_dataset(p.ws, held, actor="u1")


def _evidence(p: Project, eid: str) -> dict[str, Any]:
    got = p.get("evidence")
    assert got.status_code == 200, got.text
    return next(e for e in got.json()["data"]["evidence"] if e["id"] == eid)


def _logp(p: Project) -> tuple[dict[str, Any], dict[str, Any]]:
    got = p.get("inputs")
    assert got.status_code == 200, got.text
    page = got.json()["data"]
    row = next(r for r in page["compound"] if r["id"] == "phys.logp")
    record = next(r for r in page["records"] if r["id"] == "phys.logp")
    return row, record


@pytest.mark.req("T-47", "F-402")
def test_a_value_cited_from_a_file_blinded_later_is_masked_in_get_evidence_and_on_the_inputs_row(project):
    p = project(blinding=True)
    sha, eid = _cited(p)
    # before the study is blinded: as written
    item = _evidence(p, eid)
    assert item["value"] == 2.7 and item["quote"] == QUOTE and item["withheld"] is None
    row, record = _logp(p)
    assert row["value"] == 2.7 and row["withheld"] is None and row["sources"][0]["quote"] == QUOTE
    assert record["value"] == 2.7

    _blind(p, sha)
    item = _evidence(p, eid)
    assert item["withheld"] == WITHHELD
    assert item["value"] is None and item["value_pksim"] is None and item["quote"] == "" and item["conversion"] == ""
    assert not _digits([item["note"], item["decision_reason"], item["conditions"], item["source"]["locator"],
                        item["flags"]]), item
    assert item["source"]["doc_sha256"] == sha and item["state"] == "ACCEPTED"     # which file, and its decision, stay
    assert not _says(p.get("evidence").text)
    row, record = _logp(p)
    assert row["withheld"] == WITHHELD and row["value"] is None and not _digits(row["sources"][0]["flags"])
    assert row["sources"][0]["withheld"] == WITHHELD and row["sources"][0]["value"] is None and row["sources"][0]["quote"] == ""
    assert record["value"] is None and record.get("withheld") == WITHHELD
    assert not _says(p.get("inputs").text)
    # read-side only: the stored item is as written
    stored = EvidenceItem.from_content(p.ws.latest(ArtifactKind.EVIDENCE, eid).content)
    assert stored.value == 2.7 and stored.quote == QUOTE

    # no longer blinded (the project's blinding turned off, as `PUT /blinding` stores it): shown as written again
    record = FileReadStore(str(p.store.root)).get_project("t1", "p1")
    FileWriteStore(str(p.store.root)).put_project("t1", {**record, "blinding": {"on": False, "reason": "unblinded for the test"}})
    item = _evidence(p, eid)
    assert item["value"] == 2.7 and item["quote"] == QUOTE and item["withheld"] is None
    row, record = _logp(p)
    assert row["value"] == 2.7 and row["withheld"] is None and record["value"] == 2.7


@pytest.mark.req("T-47")
def test_a_value_from_a_file_that_is_not_withheld_is_as_written_while_another_study_is_blinded(project):
    p = project(blinding=True)
    _sha, eid = _cited(p)
    other = DocumentLibrary(p.ws).add_text("Study 231-24 concentrations, 1 h 9.8 ng/mL.", "CSR 231-24.txt",
                                            role="client_report", by="u1").content["sha256"]
    _blind(p, other)
    item = _evidence(p, eid)
    assert item["value"] == 2.7 and item["quote"] == QUOTE and item["withheld"] is None
    row, _record = _logp(p)
    assert row["value"] == 2.7 and row["withheld"] is None


def _literature(p: Project, value: float) -> str:
    body = {"req_id": "REQ-phys.logp", "target": "phys.logp", "value": value, "unit": None, "source_type": "PUBLICATION",
            "doi": "10.1000/example", "quote": f"log P {value}"}
    added = p.post("evidence", body)
    assert added.status_code == 201, added.text
    eid = added.json()["data"]["id"]
    assert p.post(f"evidence/{eid}:decide", {"state": "ACCEPTED", "reason": "the paper states it"}).status_code == 200
    return eid


@pytest.mark.req("T-47", "F-402")
@pytest.mark.parametrize("other", [3.5, 8.0])          # an alternative that differs; one that conflicts (an issue)
def test_a_withheld_value_is_not_given_away_by_an_alternatives_distance_or_the_assemblys_messages(project, other):
    p = project(blinding=True)
    sha, eid = _cited(p)
    lit = _literature(p, other)
    shown = p.get("inputs").text
    assert _says(shown)                                  # before blinding: the value and the messages that quote it
    issues = json.loads(shown)["data"]["cpf"]["assembly"]["issues"]
    assert (other == 8.0) == any(_says(i["message"]) for i in issues)     # the conflict's message quotes both values
    _blind(p, sha)
    got = p.get("inputs")
    assert got.status_code == 200, got.text
    assert not _says(got.text) and QUOTE not in got.text
    page = got.json()["data"]
    row = next(r for r in page["compound"] if r["id"] == "phys.logp")
    views = {v["id"]: v for v in (*row["sources"], *row["alternatives"])}
    assert views[eid]["withheld"] == WITHHELD and views[lit]["withheld"] is None and views[lit]["value"] == other
    # the literature value's distance from the withheld one would give it back: left out wherever it is said
    assert all(a["differs_pct"] is None for a in row["alternatives"])
    for selection in (page["cpf"]["assembly"].get("sources") or {}).values():
        assert all(a["differs_pct"] is None for a in selection.get("alternatives", ()) if eid in (a["id"], selection.get("kept")))
    assert not _says(p.get("evidence").text)


@pytest.mark.req("T-47")
def test_a_withheld_values_flags_do_not_quote_it(project):
    # a fraction stated without its unit fails conversion: its flag quotes the value ("45.0 looks like a percentage")
    p = project(blinding=True)
    sha = DocumentLibrary(p.ws).add_text("Study 230-25. The unbound fraction in plasma was 45 by equilibrium dialysis.",
                                          "CSR 230-25.txt", role="client_report", by="u1").content["sha256"]
    body = {"req_id": "REQ-bind.fu", "target": "bind.fu", "value": 45.0, "unit": None, "source_type": "CLIENT_REPORT",
            "doc_sha256": sha, "page": 1, "quote": "The unbound fraction in plasma was 45 by equilibrium dialysis."}
    added = p.post("evidence", body)
    assert added.status_code == 201, added.text
    eid = added.json()["data"]["id"]
    assert any(_says(f, "45") for f in _evidence(p, eid)["flags"])
    _blind(p, sha)
    item = _evidence(p, eid)
    assert item["withheld"] == WITHHELD and not _digits(item["flags"])
    assert not _says(p.get("evidence").text, "45") and not _says(p.get("inputs").text, "45.0")
