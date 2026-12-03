"""P6: a person's Data room decision reaches the brief as theirs (J-02)."""

from __future__ import annotations

import pytest

from modeler_project.brief import FieldStatus, empty_brief
from modeler_project.brief_ops import edit_field
from modeler_project.dataroom import room_view, synthetic
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.dataroom.synthetic import delivery_zip, seed
from modeler_project.room_basis import arms_of, basis_from_view, chip_citation, decided_studies
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-41", "T-47")

_AGENT = {"agent": "A8", "model": "recorded", "prompt": "synthetic"}


def _food_room(tmp_path, monkeypatch, *, meal_times: str | None = None, meal: str | None = None,
               confirmed: bool = True) -> DataRoomStore:
    """The synthetic room with its synopsis not stating the fasting (so the food state is a decision), its meal times
    reworded to `meal_times` and a `meal` line added when given."""
    lines = list(synthetic.SYNOPSIS)
    if meal_times is not None:
        lines[6] = f"Standardised meals were served at {meal_times} after dosing."
    if meal is not None:
        lines.append(meal)
    monkeypatch.setattr(synthetic, "SYNOPSIS", tuple(lines))
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(store, use_ocr=False, workers=1)
    seed(store, confirmed=confirmed)
    syn = next(f for f in store.files() if f.path.endswith("EX-01 synopsis.pdf"))
    ext = next(e for e in store.extractions() if e.file == syn.path)
    facts = []
    for fact in ext.facts:
        if fact.field == "study.fasting":
            continue
        if fact.field == "study.meal_times" and meal_times is not None:
            fact = fact.model_copy(update={"value": meal_times, "quote": lines[6]})
        facts.append(fact)
    if meal is not None:
        facts.append(synthetic._quote("study.meal_composition", "high-fat breakfast", meal, subject="EX-01"))
    store.put_extraction(ext.model_copy(update={"facts": facts}), syn.sha256, agent=_AGENT)
    return store


def _restore_fasting(store: DataRoomStore) -> None:
    """Put the seeded extractions back, the `study.fasting` fact included."""
    seed(store, confirmed=True)


def test_a_start_edit_drops_the_decision_id_and_a_confirm_keeps_it():
    A = "qoi.applications"
    b = edit_field(empty_brief("Exampleamide", by="u1"), A, value=["APP-12"], status=FieldStatus.EDITED, by="u2",
                   citations=(), decision="applications")
    assert b.get(A).decision == "applications"
    assert edit_field(b, A, status=FieldStatus.CONFIRMED, by="u1").get(A).decision == "applications"
    for status, value in ((FieldStatus.EDITED, ["APP-05"]), (FieldStatus.NOT_APPLICABLE, None), (FieldStatus.MISSING, None)):
        assert edit_field(b, A, value=value, status=status, by="u1").get(A).decision is None


def test_arms_of_reads_a_named_arms_own_food_row_first(tmp_path, monkeypatch):
    store = _food_room(tmp_path, monkeypatch, meal_times="0 h and 4 h")
    store.decide("food:EX-01", "fasted", by="u1", reason="as suggested")
    store.decide("fed-arm:EX-01", "B", by="u1", reason="the protocol says B was fed")
    view = room_view(store)
    arms = {a.treatment: a for a in arms_of(view)}
    assert (arms["A"].food.value, arms["B"].food.value) == ("fasted", "fed")      # today B reads fasted
    assert arms["B"].food.cites == () and arms["A"].food.cites[0].quote == "Standardised meals were served at 0 h and 4 h after dosing."
    assert decided_studies(view.decisions) == frozenset({"EX-01"})
    meal = next(d for d in view.decisions if d.id == "food:EX-01").evidence[0]
    assert chip_citation(meal).quote == meal.text and chip_citation(meal.model_copy(update={"sha256": ""})) is None
    assert basis_from_view(view).arms == tuple(arms_of(view))
