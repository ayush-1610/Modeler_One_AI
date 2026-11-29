"""Read once (plan 2026-11-28, phase 1): the room store keeps a read document in memory while its file is unchanged, so
a room's rebuild and the agents' stages neither load it again nor work out its numbered parts again; a rewritten file
is read again; the memory it takes is bounded."""

from __future__ import annotations

import pytest

from modeler_intake.room import read_file
from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.dataroom import store as room_store
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import delivery, seed
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")
SHA = "a" * 64


def _store(tmp_path, name: str = "p1") -> DataRoomStore:
    return DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", name))


def _doc(text: str):
    return read_file("notes.txt", text.encode()).document


def test_a_document_is_loaded_once_while_its_file_is_unchanged_and_again_once_rewritten(tmp_path):
    store = _store(tmp_path)
    store.put_doc(SHA, _doc("first reading\n"))
    one = store.doc(SHA)
    assert store.doc(SHA) is one and _store(tmp_path).doc(SHA) is one     # another store on the same room: the same
    store.put_doc(SHA, _doc("read again with OCR\n"))
    again = store.doc(SHA)
    assert again is not one and "read again with OCR" in again.model_dump_json()
    assert sum(1 for k in room_store._DOCS.entries if k[0] == str(store._path("docs", f"{SHA}.json.gz"))) == 1   # one version
    assert store.doc("b" * 64) is None


def test_the_documents_kept_are_bounded_by_the_memory_they_take(tmp_path, monkeypatch):
    store = _store(tmp_path)
    shas = [c * 64 for c in "bcd"]
    for sha in shas:
        store.put_doc(sha, _doc(f"document {sha[0]}\n"))
    weight = len(_doc("document b\n").model_dump_json(by_alias=True)) * room_store.MEMORY_PER_JSON_BYTE
    cache = room_store.DocCache(budget=int(weight * 2.5))                   # room for two
    monkeypatch.setattr(room_store, "_DOCS", cache)
    first = store.doc(shas[0])
    store.doc(shas[1])
    assert store.doc(shas[0]) is first                                       # the first used again: kept, now newest
    store.doc(shas[2])                                                       # the third pushes out the oldest used
    assert len(cache.entries) == 2 and store.doc(shas[0]) is first
    cache.budget = weight // 2                                               # a document heavier than the budget
    store.put_doc("e" * 64, _doc("document e\n"))
    big = store.doc("e" * 64)
    assert big is not None and store.doc("e" * 64) is not big


def test_a_rooms_rebuild_works_out_no_documents_parts_again(tmp_path, monkeypatch):
    from modeler_intake import room

    store = _store(tmp_path)
    for name, data in delivery().items():
        store.add_upload(name, data, by="user:m")
    read_uploads(store, use_ocr=False, workers=1)
    seed(store, confirmed=True)
    first = room_view(store)
    made: list[object] = []
    real = room._document_parts
    monkeypatch.setattr(room, "_document_parts", lambda d: made.append(d) or real(d))
    assert room_view(store) == first and made == []                          # the same room, nothing read again
