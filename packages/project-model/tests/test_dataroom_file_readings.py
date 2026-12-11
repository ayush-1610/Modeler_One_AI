"""Frozen file readings (plan 2026-12-11 §T73, spec 2026-12-10 §5.1): one immutable reading per file content and reader
version, kept per tenant and found by the content's sha256 alone, never by the path, the project or the question."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from modeler_intake.room_specs import ColumnSpec, Fact, TableDescription
from modeler_project.dataroom.file_readings import (
    FileReading,
    ItemStatus,
    Position,
    ReaderIdentity,
    ReadFact,
    ReadingDiff,
    ReadingStore,
    reader_version,
    reading_diff,
    to_extraction,
)
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-73")

SHA = "a" * 64
PATH = "Clinical/CSR 230-25 synopsis.pdf"
RV = reader_version(checklist_version="checklists-0.1", prompt_version="reading-1", lines_version="2",
                    parser="pdf/pypdf 5.1", ocr=False)


def _store(root, tenant: str = "t1", project: str = "p1") -> ReadingStore:
    return ReadingStore(Workspace(FileProjectStore(root), tenant, project))


def _reading(value: str = "22", *, kind: str = "first", rv: str = RV, sha: str = SHA, **extra) -> FileReading:
    fact = Fact(field="study.population.n", subject="230-25", value=value, quote=f"Subjects dosed: {value}", part="p1")
    return FileReading(
        sha256=sha, kind=kind, doc_types=("csr_synopsis",),
        facts=(ReadFact(fact=fact, how="reader", item="population_n", position=Position(part="p1", line=12)),),
        tables=(TableDescription(file="", kind="concentrations", part="p3", first_line=4, last_line=20,
                                 columns=[ColumnSpec(index=1, role="time")]),),
        items=(ItemStatus(item="population_n", field="study.population.n", state="read"),
               ItemStatus(item="fasting", field="study.fasting", state="not_in_file", searched=("p1", "p2")),
               ItemStatus(item="dose", field="study.dose", state="not_in_file", searched=("p1",))),
        reader=ReaderIdentity(reader_version=rv, checklist_version="checklists-0.1", prompt_version="reading-1",
                              lines_version="2", parser="pdf/pypdf 5.1", models=("bedrock/anthropic.claude-opus-5-5",)),
        read_at=datetime(2026, 12, 11, 10, 0, tzinfo=UTC), by="run 2026-12-11T10:00:00+00:00", calls=3, cost_usd=0.42,
        **extra,
    )


def test_put_never_overwrites_and_numbers_readings(tmp_path):
    store = _store(tmp_path)
    first = store.put(_reading("22"))
    folder = tmp_path / "t1" / "readings" / SHA
    assert first.reading_id == "r001" and (folder / "r001.json").is_file()
    before = (folder / "r001.json").read_bytes()
    second = store.put(_reading("24", kind="reread", based_on="r001"))
    assert second.reading_id == "r002" and (folder / "r002.json").is_file()
    assert (folder / "r001.json").read_bytes() == before                     # the first reading is never rewritten
    assert [r.reading_id for r in store.readings(SHA)] == ["r001", "r002"]   # oldest first
    assert store.get(SHA, "r001") == first and store.get(SHA, "r002") == second
    assert store.get(SHA, "r003") is None and store.get(SHA, "../r001") is None
    # a reading id already taken is never written over: the store takes the next free one
    third = store.put(_reading("26", kind="correction", based_on="r002").model_copy(update={"reading_id": "r001"}))
    assert third.reading_id == "r003" and (folder / "r001.json").read_bytes() == before
    assert not list(folder.glob(".*.part"))
    with pytest.raises(KeyError):                                           # a reading is based on one that exists
        store.put(_reading("27", kind="reread", based_on="r009"))                                  # no temporary file is left behind


def test_first_reading_race_keeps_one(tmp_path, monkeypatch):
    # Review focus 3: two projects of the tenant read the same new file at once; one first reading is frozen
    a, b = _store(tmp_path, project="p1"), _store(tmp_path, project="p2")
    kept = a.put(_reading("22"))
    again = b.put(_reading("24"))                                            # a second, different first reading
    assert again == kept and again.facts[0].fact.value == "22"
    assert [r.reading_id for r in a.readings(SHA)] == ["r001"]

    # the interleaving that matters: B looked before A's reading was there, then tries to create the same file
    sha = "b" * 64
    real = ReadingStore.readings
    stale = {"once": True}

    def late_view(self, sha256):
        if self is b and stale.pop("once", False):
            a.put(_reading("22", sha=sha))                                   # A wins between B's look and B's write
            return ()
        return real(self, sha256)

    monkeypatch.setattr(ReadingStore, "readings", late_view)
    got = b.put(_reading("24", sha=sha))
    monkeypatch.undo()
    assert got.reading_id == "r001" and got.facts[0].fact.value == "22"
    assert [r.reading_id for r in a.readings(sha)] == ["r001"]

    # and truly at once: eight runs, one first reading
    sha = "c" * 64
    barrier, results = threading.Barrier(8), []

    def run(i: int) -> None:
        store = _store(tmp_path, project=f"p{i}")
        barrier.wait()
        results.append(store.put(_reading(str(20 + i), sha=sha)))

    threads = [threading.Thread(target=run, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len({r.reading_id for r in results}) == 1 and len({r.facts[0].fact.value for r in results}) == 1
    assert len(a.readings(sha)) == 1


def test_key_ignores_path_and_project(tmp_path):
    put = _store(tmp_path, project="p1").put(_reading())
    other = _store(tmp_path, project="p2")                                   # another project of the tenant
    assert other.current(SHA, RV) == put                                     # found by the content alone
    assert other.used(SHA, "p2") is None                                     # nothing accepted for p2 yet
    other.accept(SHA, put.reading_id, project_id="p2", by="ayush", reason="first reading of the CSR synopsis")
    assert _store(tmp_path, project="p3").used(SHA, "p2") == put
    assert "Clinical" not in (tmp_path / "t1" / "readings" / SHA / "r001.json").read_text()
    assert put.project == ""                                                 # nor which project read it first

    # current: the newest reading of that reader version any project accepted, else the first; imported never counts
    store = _store(tmp_path)
    reread = store.put(_reading("24", kind="reread", based_on=put.reading_id))
    assert store.current(SHA, RV) == put                                     # a re-read nobody accepted is not current
    store.accept(SHA, reread.reading_id, project_id="p3", by="ayush", reason="the re-read finds the full population")
    assert store.current(SHA, RV) == reread and store.used(SHA, "p2") == put
    imported = store.put(_reading("23", kind="imported", project="p9"))
    store.accept(SHA, imported.reading_id, project_id="p9", by="system", reason="kept from before the switch")
    assert store.current(SHA, RV) == reread and store.used(SHA, "p9") == imported
    with pytest.raises(ValueError, match="imported"):                       # an imported reading stays its project's
        store.accept(SHA, imported.reading_id, project_id="p2", by="ayush", reason="reuse")
    with pytest.raises(ValidationError):
        _reading(kind="imported")                                           # an imported reading names its project
    with pytest.raises(ValidationError):
        _reading(project="p1")                                              # only an imported one does


def test_tenants_do_not_see_each_other(tmp_path):
    _store(tmp_path, tenant="tenant-a").put(_reading())
    b = _store(tmp_path, tenant="tenant-b")
    assert b.current(SHA, RV) is None and b.readings(SHA) == () and b.get(SHA, "r001") is None
    assert not (tmp_path / "tenant-b" / "readings").exists()
    assert (tmp_path / "tenant-a" / "readings" / SHA / "r001.json").is_file()
    # a tenant id that cannot be a folder name, or a store with no file root: off, nothing read or written
    off = _store(tmp_path, tenant="../tenant-a")
    assert not off.available and off.readings(SHA) == () and off.current(SHA, RV) is None
    assert off.put(_reading()).reading_id == ""


def test_frozen_reading_has_no_path(tmp_path):
    reading = _store(tmp_path).put(_reading())
    assert "Clinical/" not in reading.model_dump_json()
    with pytest.raises(ValidationError, match="path"):
        ReadFact(fact=Fact(field="x", value="1", quote="x 1", file=PATH), how="code", position=Position(part="p1"))
    with pytest.raises(ValidationError, match="path"):
        FileReading.model_validate({**_reading().model_dump(), "tables": [{**_reading().tables[0].model_dump(), "file": PATH}]})
    with pytest.raises(ValidationError):                                    # frozen
        reading.kind = "reread"


def test_to_extraction_sets_path(tmp_path):
    reading = _store(tmp_path).put(_reading())
    extraction = to_extraction(reading, PATH)
    assert extraction.file == PATH
    assert [f.file for f in extraction.facts] == [PATH] and [t.file for t in extraction.tables] == [PATH]
    assert extraction.facts[0].value == "22" and extraction.facts[0].quote == "Subjects dosed: 22"
    assert extraction.not_found == ["study.fasting", "study.dose"]
    assert reading.facts[0].fact.file == "" and reading.tables[0].file == ""   # the reading itself is unchanged


def test_reader_version_changes_with_parser_and_ocr(tmp_path):
    # Review focus 4: the same bytes parsed another way give other lines, so another reader version
    base = dict(checklist_version="checklists-0.1", prompt_version="reading-1", lines_version="2", parser="pdf/pypdf 5.1")
    assert reader_version(**base, ocr=False) == RV
    assert reader_version(**base, ocr=True) != RV
    assert reader_version(**{**base, "parser": "pdf/pypdf 5.2"}, ocr=False) != RV
    for name in ("checklist_version", "prompt_version", "lines_version"):
        assert reader_version(**{**base, name: "other"}, ocr=False) != RV
    with pytest.raises(ValueError):
        reader_version(**{**base, "parser": ""}, ocr=False)                  # an unknown part is never keyed as ""
    store = _store(tmp_path)
    old = store.put(_reading())
    ocr = reader_version(**base, ocr=True)
    assert store.current(SHA, ocr) is None                                   # the old reading is not reused on new lines
    new = store.put(_reading("22", rv=ocr))
    assert new.reading_id == "r002" and store.current(SHA, ocr) == new and store.current(SHA, RV) == old


def test_accept_is_audited(tmp_path):
    root_store = FileProjectStore(tmp_path)
    store = ReadingStore(Workspace(root_store, "t1", "p1"))
    reading = store.put(_reading())
    store.accept(SHA, reading.reading_id, project_id="p1", by="ayush", reason="checked against the synopsis")
    lines = (tmp_path / "t1" / "readings" / SHA / "accepted.jsonl").read_text().splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["reading_id"] == "r001" and row["project"] == "p1" and row["by"] == "ayush"
    assert row["reason"] == "checked against the synopsis" and row["at"]
    records = [r for r in root_store.audit("t1").records() if r.event.action == "dataroom.reading.accept"]
    assert len(records) == 1
    event = records[0].event
    assert event.actor == "ayush" and event.reason == "checked against the synopsis"
    assert event.resource_id.startswith("p1/") and SHA in event.resource_id and "r001" in event.resource_id
    assert root_store.audit("t1").verify() is None
    with pytest.raises(KeyError):
        store.accept(SHA, "r009", project_id="p1", by="ayush", reason="no such reading")
    with pytest.raises(ValueError):
        store.accept(SHA, "r001", project_id="p1", by="ayush", reason=" ")
    assert len((tmp_path / "t1" / "readings" / SHA / "accepted.jsonl").read_text().splitlines()) == 1


@pytest.mark.req("T78")
def test_a_disagreement_keeps_its_values_and_gives_no_fact(tmp_path):
    """Two readings that disagree (plan T78) keep what each gave on the item's status, and the reading has no fact of
    that item: no value is chosen. A table on a status holds no path, as the reading's own tables."""
    one = ReadFact(fact=Fact(field="study.lloq", value="1.0", unit="ng/mL", quote="LLOQ: 1.0 ng/mL", part="p1"),
                   how="reader", item="lloq", position=Position(part="p1", line=4))
    two = one.model_copy(update={"how": "second", "fact": one.fact.model_copy(update={"value": "0.5"})})
    status = ItemStatus(item="lloq", field="study.lloq", state="readings_disagree", values=(one, two), reason="1.0 vs 0.5")
    reading = _reading().model_copy(update={"items": (status,), "facts": ()})
    stored = _store(tmp_path).put(FileReading.model_validate(reading.model_dump()))
    assert [v.fact.value for v in stored.items[0].values] == ["1.0", "0.5"] and stored.facts == ()
    with pytest.raises(ValidationError):          # a disagreement that keeps nothing
        ItemStatus(item="lloq", field="study.lloq", state="readings_disagree")
    with pytest.raises(ValidationError):          # a read item's values are the reading's facts
        ItemStatus(item="lloq", field="study.lloq", state="read", values=(one,))
    with pytest.raises(ValidationError):          # a fact of an item that is not read
        FileReading.model_validate({**reading.model_dump(), "facts": [one.model_dump()]})
    with pytest.raises(ValidationError):
        ItemStatus(item="be", field="study.be_result", state="readings_disagree",
                   tables=(TableDescription(file=PATH, kind="be_statistics", part="p2", first_line=3, last_line=6,
                                            columns=[ColumnSpec(index=1, role="parameter")]),))


# --- what a newer reading changes (plan T80) --------------------------------------------------------------------------


def _said(field: str, value: str, *, item: str = "", unit: str = "", note: str = "", how: str = "reader") -> ReadFact:
    fact = Fact(field=field, subject="230-25", value=value, unit=unit, note=note, quote=f"{field}: {value} {unit}", part="p1")
    return ReadFact(fact=fact, how=how, item=item, position=Position(part="p1", line=1))


def _table(value_unit: str) -> TableDescription:
    return TableDescription(file="", kind="concentrations", part="p3", first_line=4, last_line=20, value_unit=value_unit,
                            columns=[ColumnSpec(index=1, role="time")])


def _status(item: str, field: str, state: str, **extra) -> ItemStatus:
    return ItemStatus(item=item, field=field, state=state, **extra)


@pytest.mark.req("T80")
def test_diff_added_removed_changed_states():
    n22, n24 = (_said("study.population.n", v, item="population_n") for v in ("22", "24"))
    design = _said("study.design", "crossover", item="design")
    dose_mg, dose_ug = (_said("study.dose", "50", unit=u, how="open") for u in ("mg", "µg"))
    strength = _said("product.strength", "50", unit="mg", how="open")
    fasted = _said("study.fasting", "fasted", item="fasting")
    old = _reading().model_copy(update={
        "reading_id": "r001", "facts": (n22, design, dose_mg, strength), "tables": (_table("ng/mL"),),
        "items": (_status("population_n", "study.population.n", "read"), _status("design", "study.design", "read"),
                  _status("fasting", "study.fasting", "not_in_file", searched=("p1",)))})
    lloq = _status("lloq", "study.lloq", "unreadable", reason="a scanned page")
    new = old.model_copy(update={
        "reading_id": "r002", "kind": "reread", "based_on": "r001",
        # the same strength quoted from elsewhere is no change; the unit of the dose is one
        "facts": (n24, dose_ug, strength.model_copy(update={"position": Position(part="p2", line=9)}), fasted),
        "tables": (_table("µg/mL"),),
        "items": (_status("population_n", "study.population.n", "read"),
                  _status("design", "study.design", "not_in_file", searched=("p1",)),
                  _status("fasting", "study.fasting", "read"), lloq)})

    diff = reading_diff(old, new)
    assert diff.added == (fasted,)
    assert diff.removed == (design,)
    assert diff.changed == ((n22, n24), (dose_mg, dose_ug))
    assert [(a.item, a.state, b.state) for a, b in diff.states] == [("design", "read", "not_in_file"),
                                                                    ("fasting", "not_in_file", "read")]
    assert diff.new_items == (lloq,) and diff.dropped_items == ()          # an item only one side asked is never hidden
    assert diff.tables_removed == old.tables and diff.tables_added == new.tables   # a table whose unit changed

    same = reading_diff(old, old)
    assert same == ReadingDiff()
    back = reading_diff(new, old)
    assert back.added == (design,) and back.removed == (fasted,) and back.dropped_items == (lloq,)
