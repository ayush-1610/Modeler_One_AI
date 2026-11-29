"""One full-text index of a project's read files (plan 2026-11-28 §4.2 B2, phase 1 slice 4; decision D1: SQLite now,
behind this one class).

Every line of every part an agent may read (`modeler_intake.room.readable_parts`: never a page whose reading is not
trusted, R2), normalised as the agents' `search` compares it (`unmarked`), in an SQLite FTS5 table with the trigram
tokenizer, so a search finds a line that contains the text anywhere, as the scan it replaces did, not only whole words.
A search of three characters or more asks the index for the lines that hold the text's trigrams in a row, then keeps
those that contain it exactly; a shorter one, or an index that cannot be used, is answered by the scan: the answers are
the same either way, in the same order.

One writer at a time (R1): code writes it (the read stage, and a search that finds a file not indexed yet), under a
file lock across threads and processes; agents only read it, and readers do not wait (WAL). It is never the record of
anything: built from the stored readings, it can be deleted and is built again. Each file is indexed under a stamp of
its reading (`reading_stamp`); a file read again, or a change to how lines are read or graded, indexes it again."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from pathlib import Path

from modeler_intake.room import readable_parts, reading_stamp, searchable_lines, unmarked
from modeler_intake.source_model import SourceDocument
from pbpk_domain.atomic_io import file_lock

SCHEMA = 2                       # 2: each file's rows kept together, their rowids recorded
MIN_INDEXED = 3                  # the trigram tokenizer matches three characters or more


class SearchIndex:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        # False with no path, or once SQLite here cannot build or read it (no FTS5, no trigram): the scan answers
        self.usable = path is not None

    # --- writing (code only, one at a time) ---------------------------------------------------------------------------

    def update(self, docs: Mapping[str, SourceDocument]) -> int:
        """Index each document (by its file's sha256) whose reading is not indexed yet under its stamp; the number
        indexed."""
        if not self.usable or not docs:
            return 0
        try:
            stale = self._stale(docs)
            if not stale:
                return 0
            with file_lock(self.path), closing(self._connect(write=True)) as db, db:  # type: ignore[arg-type]
                done = dict(db.execute("SELECT sha, stamp FROM files").fetchall())
                todo = [sha for sha in stale if done.get(sha) != reading_stamp(docs[sha])]
                for sha in todo:
                    doc = docs[sha]
                    db.execute("DELETE FROM lines WHERE sha = ?", (sha,))
                    # a file's rows in one run of rowids, in its parts' and lines' order: a search asks one file at a
                    # time, in the order it answers in, and stops at its limit
                    first = db.execute("SELECT COALESCE(MAX(rowid), 0) + 1 FROM lines").fetchone()[0]
                    rows = [(first + i, unmarked(ln.text), sha, part.name, ln.number, ln.text)
                            for i, (part, ln) in enumerate((p, ln) for p in readable_parts(doc) for ln in p.lines)]
                    db.executemany("INSERT INTO lines (rowid, normal, sha, part, number, text) VALUES (?, ?, ?, ?, ?, ?)",
                                   rows)
                    db.execute("INSERT OR REPLACE INTO files (sha, stamp, first, last) VALUES (?, ?, ?, ?)",
                               (sha, reading_stamp(doc), first, first + len(rows) - 1))
            return len(todo)
        except sqlite3.Error:
            self.usable = False
            return 0

    def prune(self, keep: Iterable[str]) -> None:
        """Forget the files no longer in the room."""
        if not self.usable or self.path is None or not self.path.exists():
            return
        keep = set(keep)
        try:
            with file_lock(self.path), closing(self._connect(write=True)) as db, db:
                gone = [sha for (sha,) in db.execute("SELECT sha FROM files") if sha not in keep]
                for sha in gone:
                    db.execute("DELETE FROM lines WHERE sha = ?", (sha,))
                    db.execute("DELETE FROM files WHERE sha = ?", (sha,))
        except sqlite3.Error:
            self.usable = False

    # --- reading ------------------------------------------------------------------------------------------------------

    def search(self, text: str, docs: Mapping[str, tuple[str, SourceDocument]], *, limit: int = 40
               ) -> list[tuple[str, str, int, str]]:
        """The lines of `docs` (sha256 → (path, document), in the order to answer in) that contain `text` (case and
        spacing ignored), as (path, part, line number, line), at most `limit` + 1 (one more says there are more)."""
        want = unmarked(text)
        if not want:
            return []
        if len(want) >= MIN_INDEXED and self.usable:
            self.update({sha: doc for sha, (_path, doc) in docs.items()})
            found = self._query(want, docs, limit)
            if found is not None:
                return found
        return _scan(want, docs, limit)

    def _query(self, want: str, docs: Mapping[str, tuple[str, SourceDocument]], limit: int
               ) -> list[tuple[str, str, int, str]] | None:
        phrase = '"' + want.replace('"', '""') + '"'
        out: list[tuple[str, str, int, str]] = []
        try:
            with closing(self._connect()) as db:
                spans = {sha: (first, last) for sha, first, last in db.execute("SELECT sha, first, last FROM files")}
                for sha, (path, _doc) in docs.items():
                    if sha not in spans:
                        return None                       # not indexed (a writer could not): the scan answers
                    first, last = spans[sha]
                    after = first - 1
                    while len(out) <= limit:
                        rows = db.execute("SELECT rowid, part, number, text, normal FROM lines WHERE lines MATCH ? AND "
                                          "rowid > ? AND rowid <= ? ORDER BY rowid LIMIT ?",
                                          (phrase, after, last, limit + 1 - len(out))).fetchall()
                        if not rows:
                            break
                        out += [(path, part, number, line) for _r, part, number, line, normal in rows if want in normal]
                        after = rows[-1][0]
                    if len(out) > limit:
                        break
        except sqlite3.Error:
            self.usable = False
            return None
        return out[:limit + 1]

    def _stale(self, docs: Mapping[str, SourceDocument]) -> list[str]:
        if self.path is None or not self.path.exists():
            return list(docs)
        with closing(self._connect()) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA:
                return list(docs)
            done = dict(db.execute("SELECT sha, stamp FROM files").fetchall())
        return [sha for sha, doc in docs.items() if done.get(sha) != reading_stamp(doc)]

    def _connect(self, *, write: bool = False) -> sqlite3.Connection:
        """A connection; a writer's (under the file lock) builds the tables when they are missing or of another
        schema, a reader's never changes them."""
        if self.path is None:
            raise sqlite3.OperationalError("no index")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=30)
        if write:
            db.execute("PRAGMA journal_mode=WAL")
            if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA:
                db.executescript(
                    "DROP TABLE IF EXISTS files; DROP TABLE IF EXISTS lines;"
                    "CREATE TABLE files (sha TEXT PRIMARY KEY, stamp TEXT NOT NULL, first INTEGER, last INTEGER);"
                    "CREATE VIRTUAL TABLE lines USING fts5(normal, sha UNINDEXED, part UNINDEXED, number UNINDEXED, "
                    "text UNINDEXED, tokenize='trigram case_sensitive 0');"
                    f"PRAGMA user_version = {SCHEMA};")
        return db


def _scan(want: str, docs: Mapping[str, tuple[str, SourceDocument]], limit: int) -> list[tuple[str, str, int, str]]:
    """The search the index replaces, line by line (`searchable_lines`): a text under three characters, or no index."""
    out: list[tuple[str, str, int, str]] = []
    for path, doc in docs.values():
        for part, number, line, normal in searchable_lines(doc):
            if want in normal:
                out.append((path, part, number, line))
                if len(out) > limit:
                    return out
    return out


def index_of(store: object) -> SearchIndex:
    """The room's index (`DataRoomStore.index_path`)."""
    return SearchIndex(store.index_path())  # type: ignore[attr-defined]


__all__ = ["MIN_INDEXED", "SearchIndex", "index_of"]
