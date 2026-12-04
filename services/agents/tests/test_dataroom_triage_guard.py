"""The triage guard (`_holds_inputs`): a file that states a study's design, its subjects and a dose is extracted whatever
A7 sorted it as. The calibration of 2026-12-04 (free preset) lost 15 of 60 values because A7 sorted the made-up
delivery's synopsis as context and the guard did not know "Subjects withdrawn: 4" as a statement about subjects."""

from __future__ import annotations

import pytest

from modeler_agents.dataroom.stages import _holds_inputs
from modeler_intake.source.parse import parse_document
from modeler_project.dataroom import synthetic

pytestmark = pytest.mark.req("T-47")


def _delivery() -> dict[str, str]:
    return {name.rsplit("/", 1)[-1]: _holds_inputs(parse_document(data, name.rsplit("/", 1)[-1]))
            for name, data in synthetic.delivery().items()}


def test_the_calibration_synopsis_is_extracted_whatever_triage_sorted_it_as():
    why = _delivery()["EX-01 synopsis.pdf"]
    assert "crossover" in why
    assert "Subjects withdrawn" in why and "100 mg" in why


def test_no_other_file_of_the_delivery_is_forced_to_be_extracted():
    assert {name: why for name, why in _delivery().items() if why and name != "EX-01 synopsis.pdf"} == {}


@pytest.mark.parametrize("line", ["Subjects withdrawn: 4", "subjects excluded from the PK set: 2",
                                  "24 healthy subjects", "Two subjects were withdrawn",
                                  "all subjects\nwithdrawn: 4", "subjects  were   excluded"])
def test_a_line_about_the_subjects_counts_with_or_without_were(line):
    from modeler_agents.dataroom.stages import _SUBJECTS
    assert _SUBJECTS.search(line)


def test_a_cover_letter_subject_line_is_not_a_statement_about_subjects():
    from modeler_agents.dataroom.stages import _SUBJECTS
    assert not _SUBJECTS.search("Subject: the Exampleamide delivery")
