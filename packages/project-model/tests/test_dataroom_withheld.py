"""T47: what D-15 withholds of a Data room (`modeler_project.dataroom.withheld`), by the one rule (`BlindedSources`)."""

from __future__ import annotations

import pytest

from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom.model import Chip, DataRoomView, FileView, Value
from modeler_project.dataroom.withheld import withheld, withhold_room

pytestmark = pytest.mark.req("T-47")


def _file(path: str, sha: str, **kw) -> FileView:
    return FileView(path=path, name=path.rsplit("/", 1)[-1], sha256=sha, kind="pdf", **kw)


def test_a_copy_of_a_withheld_file_is_withheld_even_when_the_rule_names_no_study_for_it():
    hidden = BlindedSources(files=frozenset({"a" * 64}))          # the delivery's file, no `by` entry
    files = [_file("d/report.pdf", "a" * 64), _file("d/report.docx", "b" * 64, same_content_as="d/report.pdf"),
             _file("d/copy.pdf", "a" * 64, duplicate_of="d/report.pdf"), _file("d/other.pdf", "c" * 64)]
    held = withheld(files, hidden)
    assert held.file("a" * 64) and held.file("b" * 64) and not held.file("c" * 64)
    assert held.by("b" * 64) == []


def test_a_short_study_name_is_matched_by_its_id_fields_not_in_free_text():
    hidden = BlindedSources(names=frozenset({"study:A"}), listed={"A": "a dataset of it is entered for external validation"})
    view = DataRoomView(rules="t", files=(_file("d/x.pdf", "c" * 64),), substance=(
        Value(key="substance.mw", label="Molecular weight, a value", value=300.0, unit="g/mol"),
        Value(key="study.A.n_completed", label="Completed", value=7)))
    shown = withhold_room(view, hidden)
    assert [v.key for v in shown.substance] == ["substance.mw"]
    (line,) = [p.message for p in shown.problems if p.code == "BLINDED"]
    assert "study A (a dataset of it is entered for external validation)" in line


def test_a_value_from_a_withheld_file_is_left_out_and_nothing_changes_when_nothing_is_withheld():
    chip = Chip(file="d/report.pdf", sha256="a" * 64, part="p1", line=3, text="MW 300")
    view = DataRoomView(rules="t", files=(_file("d/report.pdf", "a" * 64),),
                        substance=(Value(key="substance.mw", label="MW", value=300.0, sources=(chip,)),))
    assert withhold_room(view, BlindedSources()) is view
    shown = withhold_room(view, BlindedSources(files=frozenset({"a" * 64}), by={"a" * 64: frozenset({"230-25"})}))
    assert shown.substance == () and shown.files[0].blinded and shown.files[0].blinded_by == ("230-25",)
