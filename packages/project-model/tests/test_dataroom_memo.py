"""Never redo (plan 2026-11-28, phase 3): a room's rebuild reads no table, checks no fact, searches no NCA setting and
fits no dissolution profile again when their inputs are unchanged, and gives the same room; a changed input is
computed again. No model is called (`synthetic.seed` writes what the agents would have answered)."""

from __future__ import annotations

import pytest

from modeler_project.dataroom import DataRoomStore, invitro, room_view
from modeler_project.dataroom import extract as extract_module
from modeler_project.dataroom import reproduce as reproduce_module
from modeler_project.dataroom.memo import Memo
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import delivery, seed
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")


def test_a_memo_computes_once_per_key_and_keeps_the_newest():
    made: list[str] = []
    memo = Memo(size=2)
    assert memo.get("a", lambda: made.append("a") or 1) == 1 and memo.get("a", lambda: made.append("a") or 2) == 1
    memo.get("b", lambda: made.append("b") or 3)
    memo.get("a", lambda: 9)                                   # used again: newest
    memo.get("c", lambda: made.append("c") or 4)               # pushes out b, the oldest used
    assert list(memo.kept) == ["a", "c"] and made == ["a", "b", "c"]


def _room(tmp_path) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    for name, data in delivery().items():
        store.add_upload(name, data, by="user:m")
    read_uploads(store, use_ocr=False, workers=1)
    seed(store, confirmed=True)
    return store


def _count(monkeypatch) -> dict[str, int]:
    counts = {"tables": 0, "facts": 0, "nca searches": 0, "fits": 0}

    def counting(module, name, what):
        real = getattr(module, name)

        def wrapped(*a, **k):
            counts[what] += 1
            return real(*a, **k)

        monkeypatch.setattr(module, name, wrapped)

    counting(extract_module, "_read_table", "tables")
    counting(extract_module, "_check_fact", "facts")
    counting(reproduce_module, "_reproduction", "nca searches")
    counting(invitro, "fit_weibull", "fits")
    return counts


def test_a_rebuild_of_an_unchanged_room_computes_nothing_again_and_gives_the_same_room(tmp_path, monkeypatch):
    store = _room(tmp_path)
    first = room_view(store)
    counts = _count(monkeypatch)
    assert room_view(store) == first
    assert counts == {"tables": 0, "facts": 0, "nca searches": 0, "fits": 0}


def test_a_changed_table_description_is_read_again_and_only_it(tmp_path, monkeypatch):
    store = _room(tmp_path)
    room_view(store)
    counts = _count(monkeypatch)
    f = next(x for x in store.files() if x.path.endswith("Dissolution pH 6.8.tsv"))
    answer, agent = store.extraction(f.sha256)
    (table,) = answer.tables
    changed = table.model_copy(update={"constants": {**table.constants, "apparatus": "USP 1 basket"}})
    store.put_extraction(answer.model_copy(update={"tables": [changed]}), f.sha256, agent=agent)
    room_view(store)
    assert counts["tables"] == 1 and counts["facts"] == 0 and counts["nca searches"] == 0
