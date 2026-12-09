"""T47: D-15 in the Data room, the rule's edges (`modeler_project.dataroom.withheld`): a copy of a withheld file is
withheld with it, by its bytes (`duplicate_of`) or its text (`same_content_as`); a study id is named as a whole token
only. Software test data, never client data."""

from __future__ import annotations

import pytest

from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom.model import DataRoomView, FileView
from modeler_project.dataroom.withheld import RoomWithheld, withheld_of, withhold_room

pytestmark = pytest.mark.req("T-47")


def _file(path: str, sha: str, **kw) -> FileView:
    return FileView(path=path, name=path.rsplit("/", 1)[-1], sha256=sha, kind="pdf", **kw)


def test_a_copy_of_a_withheld_file_is_withheld_with_it_in_either_direction():
    view = DataRoomView(rules="t", files=(
        _file("d/CSR.pdf", "a" * 64), _file("d/CSR.docx", "b" * 64, same_content_as="d/CSR.pdf"),
        _file("d/other.pdf", "c" * 64), _file("d/copy/CSR.docx", "b" * 64, duplicate_of="d/CSR.docx")))
    for withheld in ("a" * 64, "b" * 64):
        hidden = BlindedSources(files=frozenset({withheld}), by={withheld: frozenset({"230-25"})})
        w = withheld_of(view, hidden)
        assert w.file("a" * 64) and w.file("b" * 64) and not w.file("c" * 64)
        assert w.by("a" * 64) == w.by("b" * 64) == ("230-25",)
        shown = withhold_room(view, hidden)
        assert [f.blinded for f in shown.files] == [True, True, False, True]


def test_a_study_is_named_as_a_whole_token_only():
    w = RoomWithheld({"EX-01": "why"}, {})
    assert w.names("EX-01 arm A") and w.names("study.ex-01.n") and w.names("check:NCA:EX-01")
    assert not w.names("EX-011") and not w.names("REX-01") and not w.names("")


def test_nothing_withheld_returns_the_room_as_it_is():
    view = DataRoomView(rules="t", files=(_file("d/CSR.pdf", "a" * 64),))
    assert withhold_room(view, BlindedSources()) is view
