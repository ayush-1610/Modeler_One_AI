"""P6: a person's Data room decision reaches the brief as theirs (J-02)."""

from __future__ import annotations

import pytest

from modeler_project.brief import FieldStatus, empty_brief
from modeler_project.brief_ops import edit_field

pytestmark = pytest.mark.req("T-41", "T-47")


def test_a_start_edit_drops_the_decision_id_and_a_confirm_keeps_it():
    A = "qoi.applications"
    b = edit_field(empty_brief("Exampleamide", by="u1"), A, value=["APP-12"], status=FieldStatus.EDITED, by="u2",
                   citations=(), decision="applications")
    assert b.get(A).decision == "applications"
    assert edit_field(b, A, status=FieldStatus.CONFIRMED, by="u1").get(A).decision == "applications"
    for status, value in ((FieldStatus.EDITED, ["APP-05"]), (FieldStatus.NOT_APPLICABLE, None), (FieldStatus.MISSING, None)):
        assert edit_field(b, A, value=value, status=status, by="u1").get(A).decision is None
