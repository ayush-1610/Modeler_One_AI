"""P6: a person's Data room decision reaches the brief as theirs (J-02)."""

from __future__ import annotations

import pytest

from modeler_project.brief import Citation, FieldStatus, ProjectBrief, empty_brief
from modeler_project.brief_from_room import draft_from_room
from modeler_project.brief_ops import agent_set, edit_field, save_brief
from modeler_project.dataroom import room_view, synthetic
from modeler_project.dataroom.checklist import applications_decision
from modeler_project.dataroom.model import Arm, Chip, DataRoomView, InputRow, NeedValue, Option, RoomDecision, RoomStudy, Value
from modeler_project.dataroom.publish import plan_publication
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.dataroom.synthetic import QUESTION, REF, TEST, delivery_zip, seed
from modeler_project.plan import application_label
from modeler_project.room_basis import RoomBasis, RoomCite, arms_of, basis_from_view, chip_citation, decided_studies
from modeler_project.room_decisions import need_items, pending, picks, place, projected, start_codes, write
from modeler_project.steps import start_issues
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


# --- the projection, pure: picks, placements and the two items (the note 2026-11-30 §3.5, §4) ------------------------

APP = "qoi.applications"
F0, F1, F2 = "scenarios[0].food_state", "scenarios[1].food_state", "scenarios[2].food_state"
ARMS = [("EX-01", "A", REF, 100.0), ("EX-01", "B", TEST, 100.0)]
# the synthetic card, its approach also naming the food effect: it offers both applications, each alone, and none
BOTH = QUESTION.model_copy(update={"approach": "PBBM, and the food effect"})


def _view(arms, *, stated=None, route=None, meal_at_dose=(), rows=None, question=QUESTION) -> DataRoomView:
    """A room built by hand, as `assemble` builds its food rows (`pm/dataroom/assemble.py:1636-1672, 1800-1850`). Each
    arm is (study, treatment, product, dose in mg), with its study's route (oral unless `route` says) and dose. A study in
    `stated` states its food (one row, no decision); any other has `food:<sid>`, fasted suggested, its evidence one meal
    chip. A study in `meal_at_dose` has `meal:<sid>`, and while its food is not fed, `fed-arm:<sid>`; a named arm gets
    its own fed row. Choices come from `rows` (`store.decisions()`'s shape)."""
    stated, route, rows = stated or {}, route or {}, rows or {}

    def merged(d: RoomDecision) -> RoomDecision:
        made = rows.get(d.id)
        if made and made.get("chosen") in {o.id for o in d.options}:
            return d.model_copy(update={"chosen": made["chosen"], "reason": made.get("reason", ""), "by": made.get("by", ""),
                                        "at": made.get("at", "")})
        return d

    decisions, studies, inputs = [applications_decision(question, rows)], [], []
    for sid in dict.fromkeys(a[0] for a in arms):
        mine = [a for a in arms if a[0] == sid]
        way, dose = route.get(sid, "oral"), mine[0][3]
        studies.append(RoomStudy(study_id=sid, arms=tuple(Arm(treatment=t, product=p) for _s, t, p, _d in mine), facts=(
            Value(key=f"study.route[{sid}]", label="Route", value=way, as_written=way),
            Value(key=f"study.dose[{sid}]", label="Dose", value=dose, unit="mg", as_written=f"{dose:g}"))))
        if sid in stated:
            food = stated[sid]
            said = Chip(file=f"{sid} synopsis.pdf", sha256="e" * 64, part="p1", line=1, text=f"{sid} {food}")
            inputs.append(InputRow(block="protocol", owner=sid, name="Food state", label="Fed or fasted", value=food,
                                   status="sponsor", sources=(said,)))
        else:
            meal = Chip(file=f"{sid} synopsis.pdf", sha256="d" * 64, part="p1", line=2, text=f"meals of {sid}")
            ask = merged(RoomDecision(id=f"food:{sid}", title=f"Fed or fasted: {sid}", question="Which was it?",
                                      options=(Option(id="fasted", label="Fasted"), Option(id="fed", label="Fed")),
                                      suggested="fasted", evidence=(meal,)))
            decisions.append(ask)
            food = ask.chosen or ask.suggested
            inputs.append(InputRow(block="protocol", owner=sid, name="Food state", label="Fed or fasted", value=food,
                                   status="entered" if ask.chosen else "missing", decision=ask.id, sources=ask.evidence))
        if sid in meal_at_dose:
            decisions.append(merged(RoomDecision(
                id=f"meal:{sid}", title=f"Meal template for {sid}", question="Which PK-Sim meal?", on_inputs=True,
                options=(Option(id="standard", label="Standard meal"), Option(id="high_fat", label="High-fat breakfast")),
                suggested="standard")))
            if food != "fed":
                named = merged(RoomDecision(
                    id=f"fed-arm:{sid}", title=f"A meal at dosing in {sid}", question="Which arm was fed, if any?",
                    options=(Option(id="none", label="No arm: the meal is not given at dosing"),
                             *(Option(id=t, label=f"Treatment {t} was dosed fed", detail=p) for _s, t, p, _d in mine)),
                    suggested="none"))
                decisions.append(named)
                if named.chosen and named.chosen != "none":
                    inputs.append(InputRow(block="protocol", owner=f"{sid} · {named.chosen}", name="Food state",
                                           label="Fed or fasted", value="fed", status="entered", decision=named.id))
    return DataRoomView(rules="", question=question, question_confirmed=True, studies=tuple(studies),
                        decisions=tuple(decisions), inputs=tuple(inputs))


def _live(monkeypatch, store: DataRoomStore, **spec) -> DataRoomView:
    """The projection reads the hand-built room under the store's choices (`room_decisions.room_view` patched)."""
    monkeypatch.setattr("modeler_project.room_decisions.room_view", lambda s: _view(**spec, rows=s.decisions()))
    return _view(**spec, rows=store.decisions())


def _start_draft(brief: ProjectBrief) -> ProjectBrief:
    """S0 as Start drafts it from a proposal: oral, 100 mg and fasted, each DRAFTED by `code:start-reading`, the food
    citing the proposal's "after an overnight fast"; no studies."""
    fast = Citation(doc_sha256="c" * 64, page=1, quote="after an overnight fast")
    for sub, value, cites in (("route", "oral", ()), ("dose", 100, ()), ("food_state", "fasted", (fast,))):
        brief = agent_set(brief, f"scenarios[0].{sub}", value=value, unit=None, citations=cites, status=FieldStatus.DRAFTED,
                          confidence=None, by="code:start-reading")
    return brief


def _quoted_basis() -> RoomBasis:
    """The synthetic card confirmed, its question, approach and context of use each quoted from a delivered file."""
    def cite(quote: str) -> tuple[RoomCite, ...]:
        return (RoomCite(file="Exampleamide delivery/Cover letter.txt", sha256="a" * 64, part="body", quote=quote),)

    return RoomBasis(card=QUESTION, confirmed=True, applications=("pbbm_bridging_vbe",), card_cites={
        "question.text": cite("perform like the reference"), "question.approach": cite("PBBM"),
        "question.context_of_use": cite("A virtual bioequivalence check")})


def _row(decision: str, chosen: str, by: str = "u2", at: str = "t2", reason: str = "r") -> dict[str, dict[str, str]]:
    return {decision: {"id": decision, "chosen": chosen, "by": by, "at": at, "reason": reason}}


def test_the_hand_built_room_reads_as_the_assembled_one(tmp_path, monkeypatch):
    store = _food_room(tmp_path, monkeypatch, meal_times="0 h and 4 h")
    rows = {"food:EX-01": {"chosen": "fasted"}, "fed-arm:EX-01": {"chosen": "B"}}
    for made in ({}, {"food:EX-01": rows["food:EX-01"]}, rows):
        for d, r in made.items():
            store.decide(d, r["chosen"], by="u1", reason="r")
        built = _view([("EX-01", "A", REF, 100.0), ("EX-01", "B", TEST, 100.0)], meal_at_dose={"EX-01"},
                      rows=store.decisions())

        def shape(v):
            return [(a.study, a.treatment, a.product, a.food.value, bool(a.food.cites)) for a in arms_of(v)]
        assert shape(built) == shape(room_view(store))


def test_a_pick_is_a_persons_choice_while_the_card_offers_it():
    assert [projected(d) for d in ("applications", "food:EX-01", "fed-arm:EX-01", "meal:EX-01")] == [True, True, False, False]
    assert picks(_view(ARMS)) == ()                                    # suggestions only: the drafter's
    assert picks(_view([], rows=_row("applications", "food_effect"))) == ()   # the synthetic card does not offer it
    view = _view([], question=BOTH)
    assert picks(view, _row("applications", "transporter_ddi")) == ()
    (kept,) = picks(view, _row("applications", "as-on-start:APP-03+APP-12"))   # recorded, though the view predates it
    assert (kept.codes, kept.value, kept.label, kept.citations) == (("APP-03", "APP-12"), [
        "APP-03 enzyme DDI", "APP-12 food effect"], "As on Start: APP-03 enzyme DDI, APP-12 food effect", ())
    (both,) = picks(view, _row("applications", "pbbm_bridging_vbe+food_effect"), only={"applications"})
    assert both.codes == ("APP-11", "APP-12", "APP-14") and picks(view, _row("applications", "none"), only=()) == ()
    na = edit_field(empty_brief("X", by="u1"), APP, status=FieldStatus.NOT_APPLICABLE, by="u1")
    labelled = edit_field(na, APP, value=["APP-12"], status=FieldStatus.EDITED, by="u1")
    assert (start_codes(na.get(APP)), start_codes(labelled.get(APP)), start_codes(empty_brief("X", by="u1").get(APP))) == (
        frozenset({"APP-01"}), frozenset({"APP-12"}), None)


APP_ROWS = [  # (before, chosen, expected)
    (("MISSING", None, None), "food_effect", ("write", "EDITED", (), True)),
    (("DRAFTED", ["APP-11", "APP-14"], "code:data-room"), "pbbm_bridging_vbe", ("write", "CONFIRMED", (), True)),
    (("DRAFTED", ["APP-11", "APP-14"], "code:start-reading"), "food_effect", ("write", "EDITED", (), True)),
    (("EDITED", ["APP-12"], "u2", "applications"), "food_effect", ("in_brief", ..., ..., ...)),
    (("EDITED", ["APP-12"], "u2", "applications"), "pbbm_bridging_vbe", ("write", "EDITED", (), True)),
    (("EDITED", ["APP-12"], "u1"), "food_effect", ("in_brief", ..., ..., ...)),
    (("EDITED", ["APP-05"], "u1"), "food_effect", ("two_values", ..., ..., ...)),
    (("NOT_APPLICABLE", None, "u1"), "none", ("in_brief", ..., ..., ...)),
    (("NOT_APPLICABLE", None, "u1"), "food_effect", ("two_values", ..., ..., ...)),
    (("EXTRACTED", ["APP-12"], "agent:A1"), "food_effect", ("write", "CONFIRMED", None, False)),
    (("EXTRACTED", ["APP-05"], "agent:A1"), "food_effect", ("two_values", ..., ..., ...)),
    (("DRAFTED", ["APP-11", "APP-14"], "code:data-room"), "none", ("write", "EDITED", (), True)),
]
_SAID = Citation(doc_sha256="f" * 64, page=2, quote="a food-effect prediction")


@pytest.mark.parametrize("before, chosen, expected", APP_ROWS)
def test_place_follows_section_4s_applications_rows(before, chosen, expected):
    status, value, by, *decision = before
    brief = empty_brief("Exampleamide", by="u1")
    if status in ("DRAFTED", "EXTRACTED"):
        brief = agent_set(brief, APP, value=value, unit=None, citations=(_SAID,) if status == "EXTRACTED" else (),
                          status=FieldStatus(status), confidence=None, by=by)
    elif status != "MISSING":
        brief = edit_field(brief, APP, value=value, status=FieldStatus(status), by=by, decision=(decision or [None])[0])
    view = _view([], question=BOTH, rows=_row("applications", chosen, by="u3"))
    (pick,) = picks(view)
    (p,) = place(brief, pick, view)
    state, want, citations, stamp = expected
    if state != "write":
        assert (p.state, p.status, p.citations) == (state, None, None)
        return
    assert (p.state, p.status, p.citations, p.stamp) == (state, FieldStatus(want), citations, stamp)
    after, paths = write(brief, (p,))
    record = after.get(APP)
    assert record.value == [application_label(c) for c in pick.codes] and paths == [APP]     # never NOT_APPLICABLE
    assert (record.status, record.by, record.decision) == (FieldStatus(want), "u3", "applications" if stamp else None)
    assert record.citations == ((_SAID,) if citations is None else ())
    assert record.note == "the Data room's decision “Applications of the question”: " + pick.label + "; r"


def test_a_food_decision_cites_its_evidence_not_the_drafts_quote(tmp_path, monkeypatch):
    store = _food_room(tmp_path, monkeypatch)                       # food:EX-01, suggested fasted
    start = _start_draft(empty_brief("Exampleamide", by="u1"))      # S0 oral, 100, fasted by code:start-reading, citing
                                                                    # the proposal's "after an overnight fast"; no studies
    for chosen, status in (("fasted", FieldStatus.CONFIRMED), ("fed", FieldStatus.EDITED)):
        store.decide("food:EX-01", chosen, by="u2", reason="the protocol")
        view = room_view(store)
        (pick,) = picks(view)
        evidence = tuple(c for chip in next(d for d in view.decisions if d.id == "food:EX-01").evidence
                         if (c := chip_citation(chip)))
        assert pick.citations == evidence and evidence[0].quote == "Standardised meals were served at 4 h and 10 h after dosing."
        brief, _paths = write(start, place(start, pick, view))
        record = brief.get("scenarios[0].food_state")
        assert (record.value, record.status, record.citations, record.decision) == (chosen, status, evidence, "food:EX-01")
        assert record.by == "u2" and brief.get("scenarios[0].studies").value == ["EX-01"]
        assert brief.get("scenarios[1].food_state").value == chosen and len(brief.groups["scenarios"]) == 2   # B's, added


def test_an_applications_decision_over_a_draft_leaves_no_citations():
    drafted, _d, _k = draft_from_room(empty_brief("Exampleamide", by="u1"), _quoted_basis())
    assert len(drafted.get("qoi.applications").citations) == 3
    for chosen, status in (("pbbm_bridging_vbe", FieldStatus.CONFIRMED), ("none", FieldStatus.EDITED)):
        view = _view([], rows={"applications": {"id": "applications", "chosen": chosen, "by": "u2", "at": "t", "reason": "r"}})
        (pick,) = picks(view)
        brief, _paths = write(drafted, place(drafted, pick, view))
        record = brief.get("qoi.applications")
        assert (record.status, record.citations, record.decision) == (status, (), "applications")


def test_a_food_decision_on_an_intravenous_scenario_settles_its_draft_and_adds_nothing():
    arms, routes = [("EX-02", "A", "Exampleamide infusion", 100.0)], {"EX-02": "intravenous infusion"}
    drafted, _d, _k = draft_from_room(empty_brief("X", by="u1"), basis_from_view(_view(arms, route=routes)))
    assert (drafted.get("scenarios[0].route").value, drafted.get("scenarios[0].food_state").status) == (
        "iv_infusion", FieldStatus.DRAFTED)
    view = _view(arms, route=routes,
                 rows={"food:EX-02": {"id": "food:EX-02", "chosen": "fed", "by": "u2", "at": "t", "reason": "r"}})
    brief, _p = write(drafted, place(drafted, picks(view)[0], view))
    assert (brief.value("scenarios[0].food_state"), brief.get("scenarios[0].food_state").status) == ("fed", FieldStatus.EDITED)
    assert len(brief.groups["scenarios"]) == 1 and not [i for i in start_issues(brief) if i.path == "scenarios[0].food_state"]
    mine = edit_field(drafted, "scenarios[0].food_state", value="fasted", status=FieldStatus.EDITED, by="u1")
    assert pending(mine, view) == ()                                # a person's other value there: no item


def test_a_projection_whose_decision_went_away_is_kept_and_reported(tmp_path, monkeypatch):
    store = _food_room(tmp_path, monkeypatch)
    drafted, _d, _k = draft_from_room(empty_brief("Exampleamide", by="u1"), basis_from_view(room_view(store)))
    store.decide("food:EX-01", "fed", by="u2", reason="the protocol says fed")
    view = room_view(store)
    brief, _p = write(drafted, place(drafted, picks(view)[0], view))
    _restore_fasting(store)                                         # the synopsis states "after an overnight fast" again
    stated = room_view(store)
    assert not [d for d in stated.decisions if d.id == "food:EX-01"]
    again, paths, kept = draft_from_room(brief, basis_from_view(stated))
    for i in (0, 1):
        assert again.get(f"scenarios[{i}].food_state") == brief.get(f"scenarios[{i}].food_state")   # fed, by u2, its id
        assert f"scenarios[{i}].food_state" in kept and f"scenarios[{i}].food_state" not in paths
    assert pending(again, stated) == ()


def test_the_applications_items_name_the_field_both_values_and_what_a_person_may_do():
    view = _view([], question=BOTH, rows=_row("applications", "food_effect"))
    empty = empty_brief("Exampleamide", by="u1")
    (item,) = need_items(pending(empty, view), empty, view)
    assert (item.id, item.kind, item.title, item.detail, item.section, item.decision, item.path, item.takes) == (
        "brief:applications", "not_in_brief", "Not in the brief yet: Applications of the question", "It sets Applications",
        "question", "applications", "", ("apply",))
    assert item.values == (NeedValue(side="room", value="APP-12 food effect", by="u2", at="t2"),) and len(item.seen) == 64
    mine = edit_field(empty, APP, value=["APP-05"], status=FieldStatus.EDITED, by="u1")
    (item,) = need_items(pending(mine, view), mine, view)
    assert (item.id, item.kind, item.title, item.path, item.takes, item.severity) == (
        f"brief:applications:{APP}", "two_values", "Applications: Start and the room differ", APP, ("room", "start"), "warning")
    assert [(v.side, v.value, v.by, v.at) for v in item.values] == [
        ("start", "APP-05 pharmacogenomics", "u1", mine.get(APP).at.isoformat(timespec="seconds")),
        ("room", "APP-12 food effect", "u2", "t2")]
    other = edit_field(mine, APP, value=["APP-05", "APP-06"], status=FieldStatus.EDITED, by="u1")
    assert need_items(pending(other, view), other, view)[0].seen != item.seen      # Start's value changed since
    again = _view([], question=BOTH, rows=_row("applications", "food_effect", at="t3"))
    assert need_items(pending(mine, again), mine, again)[0].seen != item.seen      # a newer room choice


def test_a_food_items_takes_and_detail_say_what_keep_starts_would_do():
    drafted, _d, _k = draft_from_room(empty_brief("Exampleamide", by="u1"), basis_from_view(_view(ARMS)))
    view = _view(ARMS, rows=_row("food:EX-01", "fasted"))
    mine = edit_field(drafted, F0, value="fed", status=FieldStatus.EDITED, by="u1")
    apply, two = need_items(pending(mine, view), mine, view)
    assert (apply.id, apply.detail, two.id, two.title, two.takes) == (
        "brief:food:EX-01", "It sets Scenario 2: food state", f"brief:food:EX-01:{F0}",
        "Scenario 1: food state: Start and the room differ", ("room", "start"))
    assert two.detail == "Keep Start's records “fed” as the room's choice for EX-01 and sets it on Scenario 2: food state"
    assert [(v.side, v.value, v.by) for v in two.values] == [("start", "fed", "u1"), ("room", "fasted", "u2")]
    assert two.sources == next(d for d in view.decisions if d.id == "food:EX-01").evidence
    shown = need_items(pending(mine, view), mine, view)[1].seen
    moved = edit_field(mine, "scenarios[0].dose", value=50, status=FieldStatus.EDITED, by="u1")
    assert two.seen == shown and need_items(pending(moved, view), moved, view)[1].seen != shown   # the scenario changed
    both = edit_field(mine, F1, value="fasted", status=FieldStatus.EDITED, by="u1")
    (two,) = need_items(pending(both, view), both, view)
    assert (two.takes, two.detail) == (("room",), "EX-01's other scenarios hold another value")
    gone = edit_field(drafted, F0, status=FieldStatus.NOT_APPLICABLE, by="u1")
    _apply, two = need_items(pending(gone, view), gone, view)
    assert (two.takes, two.detail, two.values[0].value) == (("room",), "Start's value is not fed or fasted", "not applicable")
    meal = _view(ARMS, meal_at_dose={"EX-01"}, rows=_row("food:EX-01", "fed"))
    fasted = edit_field(drafted, F0, value="fasted", status=FieldStatus.EDITED, by="u1")
    _apply, two = need_items(pending(fasted, meal), fasted, meal)
    assert (two.takes, two.detail) == (("room",), "a meal of EX-01 could name a fed arm: choose fasted in the room's decision")


def test_a_named_fed_arms_scenario_projected_fasted_offers_only_the_rooms_fed():
    drafted, _d, _k = draft_from_room(empty_brief("Exampleamide", by="u1"), basis_from_view(_view(ARMS)))
    before = _view(ARMS, meal_at_dose={"EX-01"}, rows=_row("food:EX-01", "fasted"))
    projected_brief, paths = write(drafted, pending(drafted, before))          # both fasted, before B was named
    assert paths == [F0, F1] and projected_brief.get(F1).decision == "food:EX-01"
    named = _view(ARMS, meal_at_dose={"EX-01"}, rows={**_row("food:EX-01", "fasted"),
                                                      **_row("fed-arm:EX-01", "B", by="u3", at="t3", reason="B was fed")})
    assert {a.treatment: a.food.value for a in arms_of(named)} == {"A": "fasted", "B": "fed"}
    (p,) = pending(projected_brief, named)
    assert (p.path, p.state, p.pick.decision, p.fed_arm.decision, p.fed_arm.label, p.fed_arm.value) == (
        F1, "two_values", "food:EX-01", "fed-arm:EX-01", "Treatment B was dosed fed", "fed")
    (item,) = need_items((p,), projected_brief, named)
    assert (item.id, item.takes, item.detail) == (f"brief:food:EX-01:{F1}", ("room",),
                                                  "The room names this arm fed (“A meal at dosing in EX-01”)")
    assert (item.values[1].value, item.values[1].by, item.values[1].at) == ("fed", "u3", "t3")
    assert [x.path for x in pending(drafted, named)] == [F0]          # B's own fed scenario, never projected: nothing


# the hand-built room's meal chip as a citation (`_view`): a decided study's evidence
MEALS = chip_citation(Chip(file="EX-01 synopsis.pdf", sha256="d" * 64, part="p1", line=2, text="meals of EX-01"))


def _scenarios(*specs) -> ProjectBrief:
    """Scenarios at oral 100 mg, each (studies or None, product, food): "room" the room's fasted draft citing the meal
    chip; "said" a room draft citing another study's statement; "projected" this decision's fasted, by u2; "other-id"
    fasted carrying another study's decision."""
    brief = empty_brief("Exampleamide", by="u1")
    for i, (studies, product, how) in enumerate(specs):
        cites = (Citation(doc_sha256="e" * 64, page=1, quote="EX-07 fasted"),) if how == "said" else (MEALS,)
        for sub, value, cited in (("route", "oral", ()), ("dose", 100, ()), ("product", product, ()),
                                  ("food_state", "fasted", cites)):
            brief = agent_set(brief, f"scenarios[{i}].{sub}", value=value, unit=None, citations=cited,
                              status=FieldStatus.DRAFTED, confidence=None, by="code:data-room")
        if studies:
            brief = agent_set(brief, f"scenarios[{i}].studies", value=studies, unit=None, citations=(),
                              status=FieldStatus.DRAFTED, confidence=None, by="code:data-room")
        if how in ("projected", "other-id"):
            brief = edit_field(brief, f"scenarios[{i}].food_state", value="fasted", status=FieldStatus.EDITED, by="u2",
                               citations=(MEALS,), decision="food:EX-01" if how == "projected" else "food:EX-09")
    return brief


TARGET_CASES = [  # (case, the brief's scenarios, the room, expected (path, state, set_studies, add) per placement)
    ("a leftover of the study a taking arm fits", [(["EX-01"], REF, "room"), (["EX-01"], TEST, "room"), (["EX-01"], REF, "room")],
     "fasted", [(F0, "write", False, False), (F1, "write", False, False), (F2, "write", False, False)]),
    ("a leftover of the study no arm fits", [(["EX-01"], REF, "room"), (["EX-01"], TEST, "room"), (["EX-01"], "Other", "room")],
     "named", [(F0, "write", False, False), (F2, "write", False, False)]),
    ("a leftover only the named fed arm fits", [(["EX-01"], REF, "room"), (["EX-01"], TEST, "room"), (["EX-01"], TEST, "room")],
     "named", [(F0, "write", False, False)]),
    ("such a leftover still projected fasted", [(["EX-01"], REF, "room"), (["EX-01"], TEST, "room"),
                                                (["EX-01"], TEST, "projected")],
     "named", [(F0, "write", False, False), (F2, "two_values", False, False)]),
    ("revision 8.5's duplicate", [(["EX-01"], REF, "room"), (None, REF, "room")],
     "fasted", [(F0, "write", False, False), (F1, "write", True, False), (F2, "write", False, True)]),
    ("another study's room draft is no duplicate", [(["EX-01"], REF, "room"), (None, REF, "said")],
     "fasted", [(F0, "write", False, False), (F2, "write", False, True)]),
    ("another decision's id", [(["EX-01"], REF, "room"), (["EX-01"], TEST, "other-id")],
     "fasted", [(F0, "write", False, False), (F2, "write", False, True)]),
    ("an intravenous arm gets no scenario added", [], "intravenous", []),
]


@pytest.mark.parametrize("case, specs, room, expected", TARGET_CASES, ids=[c[0] for c in TARGET_CASES])
def test_place_finds_a_food_decisions_targets(case, specs, room, expected):
    fasted = _row("food:EX-01", "fasted")
    view = {"fasted": _view(ARMS, rows=fasted), "intravenous": _view(ARMS, route={"EX-01": "intravenous infusion"}, rows=fasted),
            "named": _view(ARMS, meal_at_dose={"EX-01"}, rows={**fasted, **_row("fed-arm:EX-01", "B")})}[room]
    brief = _scenarios(*specs)
    (pick,) = picks(view)
    placed = place(brief, pick, view)
    assert [(p.path, p.state, p.set_studies, p.add) for p in placed] == expected
    after, _paths = write(brief, placed)
    for p in placed:
        if p.set_studies or p.add:
            assert after.get(p.path.replace("food_state", "studies")).value == ["EX-01"]


def _synthetic(tmp_path) -> Workspace:
    """The synthetic room: food stated, every decision made as suggested (test_brief_from_room's `_room`)."""
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    store = DataRoomStore(ws)
    store.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(store, use_ocr=False, workers=1)
    seed(store, confirmed=True)
    store.set_question(BOTH, by="u1", confirmed=True, reason="the card also names the food effect")   # so it offers food_effect
    for d in room_view(store).decisions:
        store.decide(d.id, d.suggested, by="Dr Modeller", reason="as suggested")
    return ws


def test_the_send_is_refused_while_a_brief_item_is_open(tmp_path):
    ws = _synthetic(tmp_path)               # test_brief_from_room.py's `_room`, copied: food stated, all decided
    store = DataRoomStore(ws)
    DIFFER = "the brief and the room's decisions differ: "

    def differ(view, **kw) -> str:
        return next((b for b in plan_publication(view, by="u1", **kw).blocked if b.startswith(DIFFER)), "")

    mine = edit_field(empty_brief("Exampleamide", by="u1"), "qoi.applications", value=["APP-05"], status=FieldStatus.EDITED, by="u1")
    save_brief(ws, mine, actor="u1", reason="Start")
    store.decide("applications", "food_effect", by="u2", reason="the question is the food effect")
    assert ("Applications: Start says APP-05 pharmacogenomics, the room APP-12 food effect (settle it in Needs you)"
            in differ(room_view(store), ws=ws))
    drafted = agent_set(empty_brief("Exampleamide", by="u1"), "qoi.applications", value=["APP-11", "APP-14"], unit=None, citations=(),
                        status=FieldStatus.DRAFTED, confidence=None, by="code:data-room")
    save_brief(ws, drafted, actor="code:data-room", reason="drafted")
    view = room_view(store)
    assert "Applications of the question: not in the brief yet (Apply it in Needs you)" in differ(view, ws=ws)
    applied, _p = write(drafted, pending(drafted, view), by="u1")
    save_brief(ws, applied, actor="u1", reason="applied")
    assert differ(view, ws=ws) == "" and differ(view) == ""          # settled; and without `ws` nothing is read
