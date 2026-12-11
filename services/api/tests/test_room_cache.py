"""T94: the kept Data room is kept by exactly what it is made from: the store's own folder and its files' bytes (and the
slot review's evidence), never a file's time or size. Two stores with the same ids, names, sizes and times get their own
rooms; a file rewritten with the same size and time gives a new room (D-15: a stale room could show what is withheld).
The other read caches keyed by time or size (`DocCache`, `formulation_way`) follow the same rule."""

from __future__ import annotations

import gzip
import os

import pytest

from modeler_api import room_cache
from modeler_project import FileProjectStore, Workspace
from modeler_project import formulation_way as fw
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom import store as store_module

pytestmark = pytest.mark.req("T-94")
WHEN = 1_700_000_000_000_000_000


def _fake_rooms(monkeypatch) -> list[str]:
    """`room_view` replaced by one that returns the bytes of writing.json, so a room shows the files it was made from."""
    made: list[str] = []

    def view(room: DataRoomStore):
        made.append(text := (room.base / "writing.json").read_text())
        return text
    monkeypatch.setattr(room_cache, "room_view", view)
    return made


def _write(path, text: str) -> None:
    """Write in place (the inode kept) and pin the time, as a rewrite in the same clock tick would leave it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        handle.write(text)
    os.utime(path, ns=(WHEN, WHEN))


def _store(root, text: str) -> DataRoomStore:
    room = DataRoomStore(Workspace(FileProjectStore(root), "t1", "p1"))
    _write(room.base / "writing.json", text)
    return room


def test_two_stores_with_the_same_ids_names_sizes_and_times_get_their_own_rooms(tmp_path, monkeypatch):
    _fake_rooms(monkeypatch)
    a, b = _store(tmp_path / "a", '{"x": "aaa"}'), _store(tmp_path / "b", '{"x": "bbb"}')
    assert room_cache.room_of(a) == '{"x": "aaa"}'
    assert room_cache.room_of(b) == '{"x": "bbb"}'
    # the same files under another folder are another store's room too
    c = _store(tmp_path / "c", '{"x": "aaa"}')
    made = _fake_rooms(monkeypatch)
    room_cache.room_of(c)
    assert made == ['{"x": "aaa"}']


def test_a_file_rewritten_with_the_same_size_and_time_gives_a_new_room(tmp_path, monkeypatch):
    made = _fake_rooms(monkeypatch)
    room = _store(tmp_path, '{"withheld": "no "}')
    assert room_cache.room_of(room) == '{"withheld": "no "}'
    assert room_cache.room_of(room) == '{"withheld": "no "}' and len(made) == 1       # unchanged: kept
    _write(room.base / "writing.json", '{"withheld": "yes"}')
    assert room_cache.room_of(room) == '{"withheld": "yes"}' and len(made) == 2


def test_the_skipped_records_do_not_assemble_the_room_again_and_the_slot_reviews_evidence_does(tmp_path, monkeypatch):
    made = _fake_rooms(monkeypatch)
    room = _store(tmp_path, "{}")
    room_cache.room_of(room)
    _write(room.base / "run.json", '{"state": "running"}')
    _write(room.base / "publications" / "pub-1.json", "{}")
    room_cache.room_of(room)
    assert len(made) == 1
    _write(room.base.parent / "artifacts" / "evidence" / "ev-sr-abc" / "v0001.json", "{}")       # a slot choice (T69)
    room_cache.room_of(room)
    assert len(made) == 2
    _write(room.base.parent / "artifacts" / "evidence" / "ev-sr-abc" / "v0002.json", "{}")       # decided
    room_cache.room_of(room)
    assert len(made) == 3


def test_a_read_document_rewritten_with_the_same_size_and_time_is_read_again(tmp_path, monkeypatch):
    monkeypatch.setattr(store_module.SourceDocument, "model_validate_json", classmethod(lambda cls, raw: raw.decode()))
    cache, path = store_module.DocCache(), tmp_path / "doc.json.gz"
    for text in ("first", "other"):
        with path.open("wb") as handle:
            handle.write(gzip.compress(text.encode(), mtime=0))
        os.utime(path, ns=(WHEN, WHEN))
        assert cache.get(path) == text
    assert len(cache.entries) == 1                       # the file's earlier version is dropped


def test_the_formulation_ways_kept_readings_follow_content_not_time_or_size(tmp_path):
    log = tmp_path / "facts.jsonl"
    _write(log, '{"a": 1}\n')
    before = fw._signature(log)
    _write(log, '{"a": 2}\n')
    assert fw._signature(log) != before and fw._signature(tmp_path / "missing") is None

    ws = Workspace(FileProjectStore(tmp_path / "root"), "t1", "p1")
    record = tmp_path / "root" / "t1" / "projects" / "p1" / "artifacts" / "client_submission" / "sub-1"
    _write(record / "v0001.json", "{}")
    os.utime(record, ns=(WHEN, WHEN))
    first = fw._sheets_signature(ws)
    _write(record / "v0002.json", "{}")
    os.utime(record, ns=(WHEN, WHEN))                    # the folder's time as it was: a second version, same tick
    assert fw._sheets_signature(ws) != first


def test_a_room_made_while_a_file_changed_is_not_kept_under_the_older_stamp(tmp_path, monkeypatch):
    room = _store(tmp_path, '{"withheld": "yes"}')
    made: list[str] = []

    def view(r: DataRoomStore):
        text = (r.base / "writing.json").read_text()
        if not made:                                     # a reviewer's write lands while the room is assembled
            _write(r.base / "writing.json", '{"withheld": "no "}')
            text = (r.base / "writing.json").read_text()
        made.append(text)
        return text
    monkeypatch.setattr(room_cache, "room_view", view)
    room_cache.room_of(room)
    _write(room.base / "writing.json", '{"withheld": "yes"}')       # the earlier bytes again: the earlier stamp
    assert room_cache.room_of(room) == '{"withheld": "yes"}' and len(made) == 2


def test_the_slot_reviews_evidence_counts_before_the_room_has_a_folder(tmp_path, monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(room_cache, "room_view", lambda r: calls.append(1) or len(calls))
    room = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    assert not room.base.exists()
    room_cache.room_of(room)
    _write(room.base.parent / "artifacts" / "evidence" / "ev-sr-abc" / "v0001.json", "{}")
    assert room_cache.room_of(room) == 2
