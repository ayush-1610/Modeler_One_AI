"""The room's full-text index (plan 2026-11-28 §4.2, phase 1 slice 4): built once when the files are read, by code, and
asked by every agent's `search`; the same lines in the same order as the scan it replaces, whatever is searched."""

from __future__ import annotations

import random
import threading

import pytest

from modeler_intake import synthetic
from modeler_intake.room import read_file, searchable_lines
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom import search_index
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.search_index import SearchIndex, _scan, index_of
from modeler_project.dataroom.synthetic import delivery
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")


def _room(tmp_path) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    for name, data in delivery().items():
        store.add_upload(name, data, by="user:m")
    read_uploads(store, use_ocr=False, workers=1)
    return store


def _docs(store: DataRoomStore) -> dict:
    return {f.sha256: (f.path, store.doc(f.sha256)) for f in store.files() if not f.duplicate_of and store.doc(f.sha256)}


def test_the_files_are_indexed_once_when_read_and_a_file_gone_is_forgotten(tmp_path):
    store = _room(tmp_path)
    docs = _docs(store)
    index = index_of(store)
    assert store.index_path().exists() and index.update({sha: d for sha, (_p, d) in docs.items()}) == 0   # all done
    gone = next(iter(docs))
    index.prune(sha for sha in docs if sha != gone)
    assert index.update({gone: docs[gone][1]}) == 1                       # asked again: indexed again


def test_the_index_answers_as_the_scan_does_whatever_is_searched(tmp_path):
    store = _room(tmp_path)
    docs, index = _docs(store), index_of(store)
    lines = [normal for _p, doc in docs.values() for *_x, normal in searchable_lines(doc)]
    rng = random.Random(7)
    wanted = ["exampleamide", "lot-r", "ng/ml", "0.5", "ex-01", "nothing like this", "a", "%"]
    for _ in range(150):                                   # pieces of real lines, cut anywhere, of any length
        line = rng.choice(lines)
        if len(line) > 3:
            start = rng.randrange(len(line) - 2)
            wanted.append(line[start:start + rng.randint(1, 25)])
    used = 0
    for text in wanted:
        want = search_index.unmarked(text)
        used += len(want) >= search_index.MIN_INDEXED
        for limit in (40, 3):
            assert index.search(text, docs, limit=limit) == (_scan(want, docs, limit) if want else []), text
    assert used > 100                                      # most of them answered by the index, not the scan
    one = dict([next(iter(docs.items()))])                 # one file asked for: only its lines
    assert {path for path, *_r in index.search("1", one)} <= {p for p, _d in one.values()}


def test_a_page_not_sent_to_the_agents_is_not_in_the_index(tmp_path):
    from modeler_intake.ocr import OcrReading
    from modeler_intake.source_model import Word

    class Engine:
        name, version = "stub-ocr", "1"

        def words(self, data, page):
            return self.read(data, page).words

        def read(self, data, page):
            words = tuple(Word(index=k, text=t, box=(56.0 + 40 * k, 100.0, 90.0 + 40 * k, 110.0))
                          for k, t in enumerate(["assay", "99.8%"], 1))
            return OcrReading(words=words, confidence=0.9, agreement=0.4)

    scan = synthetic.scanned_pdf()
    doc = read_file(scan.name, scan.data, ocr=Engine()).document
    index = SearchIndex(tmp_path / "search.sqlite")
    docs = {"s" * 64: (scan.name, doc)}
    assert index.search("assay", docs) == [] and index.search("certificate", docs)          # p2 unreadable: left out


def test_with_no_usable_index_the_scan_answers(tmp_path, monkeypatch):
    store = _room(tmp_path)
    docs = _docs(store)
    expected = _scan("exampleamide", docs, 40)
    assert SearchIndex(None).search("Exampleamide", docs) == expected
    broken = SearchIndex(tmp_path / "other" / "search.sqlite")

    def refuse(*_a, **_k):
        raise search_index.sqlite3.OperationalError("no such tokenizer: trigram")

    monkeypatch.setattr(search_index.sqlite3, "connect", refuse)
    assert broken.search("Exampleamide", docs) == expected and broken.usable is False


def test_two_writers_at_once_index_each_file_once(tmp_path):
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    for name, data in delivery().items():
        store.add_upload(name, data, by="user:m")
    from modeler_project.dataroom.reading import read_uploads as read

    read(store, use_ocr=False, workers=1)
    store.index_path().unlink()
    docs = {sha: d for sha, (_p, d) in _docs(store).items()}
    counts: list[int] = []
    threads = [threading.Thread(target=lambda: counts.append(index_of(store).update(docs))) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(counts) == len(docs) and index_of(store).update(docs) == 0
