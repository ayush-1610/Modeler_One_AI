"""P6: a person's Data room decision reaches the brief as theirs (J-02)."""

from __future__ import annotations

from itertools import pairwise

import pytest

from modeler_project import room_basis
from modeler_project.artifacts import ArtifactKind, ArtifactVersion
from modeler_project.brief import Citation, FieldRecord, FieldStatus, ProjectBrief, empty_brief, parse_path, remove_item
from modeler_project.brief_from_room import CODE, decided_food, draft_from_room, match, wanted_scenarios
from modeler_project.brief_ops import BRIEF_ID, agent_set, edit_field, save_brief
from modeler_project.dataroom import room_view, synthetic
from modeler_project.dataroom.checklist import applications_decision
from modeler_project.dataroom.model import (
    Arm,
    Chip,
    DataRoomView,
    InputRow,
    NeedItem,
    NeedValue,
    Option,
    RoomDecision,
    RoomStudy,
    Value,
)
from modeler_project.dataroom.publish import _brief_apart, plan_publication
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.dataroom.synthetic import QUESTION, REF, TEST, delivery_zip, seed
from modeler_project.plan import application_label
from modeler_project.room_basis import RoomBasis, RoomCite, arms_of, basis_from_view, chip_citation, decided_studies
from modeler_project.room_decisions import (
    SettleRefused,
    need_items,
    pending,
    picks,
    place,
    project_decision,
    projected,
    settle,
    start_codes,
    write,
)
from modeler_project.steps import start_issues, start_problems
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
    assert arms["B"].food.cites == ()
    assert arms["A"].food.cites[0].quote == "Standardised meals were served at 0 h and 4 h after dosing."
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
    written = write(brief, (p,))
    after, paths = written.brief, written.paths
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
        brief = write(start, place(start, pick, view)).brief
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
        brief = write(drafted, place(drafted, pick, view)).brief
        record = brief.get("qoi.applications")
        assert (record.status, record.citations, record.decision) == (status, (), "applications")


def test_a_food_decision_on_an_intravenous_scenario_settles_its_draft_and_adds_nothing():
    arms, routes = [("EX-02", "A", "Exampleamide infusion", 100.0)], {"EX-02": "intravenous infusion"}
    drafted, _d, _k = draft_from_room(empty_brief("X", by="u1"), basis_from_view(_view(arms, route=routes)))
    assert (drafted.get("scenarios[0].route").value, drafted.get("scenarios[0].food_state").status) == (
        "iv_infusion", FieldStatus.DRAFTED)
    view = _view(arms, route=routes,
                 rows={"food:EX-02": {"id": "food:EX-02", "chosen": "fed", "by": "u2", "at": "t", "reason": "r"}})
    brief = write(drafted, place(drafted, picks(view)[0], view)).brief
    assert (brief.value("scenarios[0].food_state"), brief.get("scenarios[0].food_state").status) == ("fed", FieldStatus.EDITED)
    assert len(brief.groups["scenarios"]) == 1 and not [i for i in start_issues(brief) if i.path == "scenarios[0].food_state"]
    mine = edit_field(drafted, "scenarios[0].food_state", value="fasted", status=FieldStatus.EDITED, by="u1")
    assert pending(mine, view) == ()                                # a person's other value there: no item


def test_a_projection_whose_decision_went_away_is_kept_and_reported(tmp_path, monkeypatch):
    store = _food_room(tmp_path, monkeypatch)
    drafted, _d, _k = draft_from_room(empty_brief("Exampleamide", by="u1"), basis_from_view(room_view(store)))
    store.decide("food:EX-01", "fed", by="u2", reason="the protocol says fed")
    view = room_view(store)
    brief = write(drafted, place(drafted, picks(view)[0], view)).brief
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
    written = write(drafted, pending(drafted, before))                         # both fasted, before B was named
    projected_brief, paths = written.brief, written.paths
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
# A1's quote of a scenario's food, from the proposal (`_scenarios`' "extracted")
PROPOSAL = Citation(doc_sha256="f" * 64, page=1, quote="the 100 mg test tablet after an overnight fast")


def _scenarios(*specs) -> ProjectBrief:
    """Scenarios at oral 100 mg, each (studies or None, product, food): "room" the room's fasted draft citing the meal
    chip; "said" a room draft citing another study's statement; "projected" this decision's fasted, by u2; "other-id"
    fasted carrying another study's decision; "extracted" a document's fasted, A1's, quoting the proposal (`PROPOSAL`)."""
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
        if how == "extracted":
            brief = agent_set(brief, f"scenarios[{i}].food_state", value="fasted", unit=None, citations=(PROPOSAL,),
                              status=FieldStatus.EXTRACTED, confidence="A", by="agent:A1")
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
    # §4's food row "EXTRACTED and the like, same value": CONFIRMED with citations kept, no decision id and no `studies`
    ("a document's value equal to the choice on a pass-4 scenario", [(["EX-01"], REF, "room"), (None, TEST, "extracted")],
     "fasted", [(F0, "write", False, False), (F1, "write", True, False)]),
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
    after = write(brief, placed).brief
    for p in placed:
        if (p.set_studies and p.stamp) or p.add:              # studies first, when the food takes the decision id
            assert after.get(p.path.replace("food_state", "studies")).value == ["EX-01"]
        if brief.get(p.path).status is FieldStatus.EXTRACTED:  # §4: confirmed with its quote, no decision id, no studies
            record = after.get(p.path)
            assert (record.value, record.status, record.by, record.citations, record.decision) == (
                "fasted", FieldStatus.CONFIRMED, "u2", (PROPOSAL,), None)
            assert after.get(p.path.replace("food_state", "studies")).value is None
        if p.add:                                                 # departure 11: and its arm's drafts, by code
            assert {"route", "dose", "product"} <= set(p.draft or {})
            assert all((after.get(p.path.replace("food_state", k)).value, after.get(p.path.replace("food_state", k)).by)
                       == (v, CODE) for k, (v, _c) in p.draft.items())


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

    mine = edit_field(empty_brief("Exampleamide", by="u1"), "qoi.applications", value=["APP-05"], status=FieldStatus.EDITED,
                      by="u1")
    save_brief(ws, mine, actor="u1", reason="Start")
    store.decide("applications", "food_effect", by="u2", reason="the question is the food effect")
    assert ("Applications: Start says APP-05 pharmacogenomics, the room APP-12 food effect (settle it in Needs you)"
            in differ(room_view(store), ws=ws))
    drafted = agent_set(empty_brief("Exampleamide", by="u1"), "qoi.applications", value=["APP-11", "APP-14"], unit=None,
                        citations=(), status=FieldStatus.DRAFTED, confidence=None, by="code:data-room")
    save_brief(ws, drafted, actor="code:data-room", reason="drafted")
    view = room_view(store)
    assert "Applications of the question: not in the brief yet (Apply it in Needs you)" in differ(view, ws=ws)
    applied = write(drafted, pending(drafted, view), by="u1").brief
    save_brief(ws, applied, actor="u1", reason="applied")
    assert differ(view, ws=ws) == "" and differ(view) == ""          # settled; and without `ws` nothing is read


# --- the decide's projection and the clicks, under the brief lock (the note §3.5 `project_decision`, `settle`; §5) ----

EDITED, CONFIRMED, DRAFTED = FieldStatus.EDITED, FieldStatus.CONFIRMED, FieldStatus.DRAFTED
F3 = "scenarios[3].food_state"


def _head(ws: Workspace) -> ProjectBrief:
    return ProjectBrief.from_content(ws.latest(ArtifactKind.BRIEF, BRIEF_ID).content)


def _asks(item: NeedItem, take: str) -> str:
    """What a click on `item` asks for, as the item showed it (`overview.tsx`): Start's side for [Keep Start's], else the
    room's."""
    return next((v.value for v in item.values if v.side == ("start" if take == "start" else "room")), "")


def _with_two_values(tmp_path) -> tuple[Workspace, DataRoomStore]:
    """The synthetic room (`_synthetic`) and a brief with Start's APP-05 (EDITED by u1); then the room's `food_effect`
    by u2, decided with no projection."""
    ws = _synthetic(tmp_path)
    store = DataRoomStore(ws)
    mine = edit_field(empty_brief("Exampleamide", by="u1"), APP, value=["APP-05"], status=EDITED, by="u1")
    save_brief(ws, mine, actor="u1", reason="Start")
    store.decide("applications", "food_effect", by="u2", reason="the food effect")
    return ws, store


def test_settle_refuses_what_changed_and_writes_nothing_twice(tmp_path):
    ws, store = _with_two_values(tmp_path)          # Start's APP-05 by u1; the room's food_effect by u2, not projected

    def shown():
        read, view = store.decisions(), room_view(store)
        head = _head(ws)
        (item,) = need_items(pending(head, view), head, view)
        return read, view, item
    read, view, item = shown()
    version, room = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version, _asks(item, "room")
    with pytest.raises(SettleRefused, match="changed since it was shown"):
        settle(store, view, read, decision="applications", take="room", path=item.path, seen="0" * 64, value=room, by="u1")
    with pytest.raises(SettleRefused, match="not offered"):
        settle(store, view, read, decision="applications", take="apply", path=item.path, seen=item.seen, value=room,
               by="u1")
    store.decide("applications", "pbbm_bridging_vbe", by="u3", reason="the question is the bridging")
    with pytest.raises(SettleRefused, match="changed since it was shown"):
        settle(store, view, read, decision="applications", take="room", path=item.path, seen=item.seen, value=room,
               by="u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version
    read, view, item = shown()
    room = _asks(item, "room")
    assert settle(store, view, read, decision="applications", take="room", path=item.path, seen=item.seen, value=room,
                  by="u1") == ["qoi.applications"]
    assert settle(store, view, read, decision="applications", take="room", path=item.path, seen=item.seen, value=room,
                  by="u1") == []
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version + 1


def test_a_decide_projects_only_the_latest_row_and_in_its_makers_name(tmp_path):
    ws, store = _with_two_values(tmp_path)
    save_brief(ws, edit_field(_head(ws), APP, status=FieldStatus.MISSING, by="u1"), actor="u1", reason="cleared on Start")
    view = room_view(store)
    stale = store.decisions()["applications"]                         # u2's food_effect
    later = store.decide("applications", "pbbm_bridging_vbe+food_effect", by="u3", reason="both")
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    assert project_decision(store, view, stale) == []                 # a later choice is in force: nothing in u2's name
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version
    assert project_decision(store, view, later) == [APP]
    head, latest = _head(ws), ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert (head.get(APP).status, head.get(APP).by, head.get(APP).decision, latest.created_by) == (
        EDITED, "u3", "applications", "u3")
    (pick,) = picks(view, store.decisions(), only={"applications"})
    assert latest.reason == f"the Data room's decision applications: {pick.label}, chosen by u3 at {later['at']}"
    plan = ws.latest(ArtifactKind.REQUIREMENTS, "main")
    assert plan is not None and plan.created_by == "u3" and plan.derived_from == (latest.ref,)   # the data plan follows
    assert project_decision(store, view, later) == []                 # already in the brief: no version, no data plan
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == latest.version


def _as_only(store: DataRoomStore) -> ProjectBrief:
    """Start's S0 fasted and S1 fed, both A's product (oral, 100 mg), typed by u1 with no studies, saved as the brief's
    version 1: B has no scenario, so a fed decide adds B's."""
    typed = empty_brief("Exampleamide", by="u1")
    for i, food in enumerate(("fasted", "fed")):
        for sub, value in (("route", "oral"), ("dose", 100), ("product", REF), ("food_state", food)):
            typed = edit_field(typed, f"scenarios[{i}].{sub}", value=value, status=EDITED, by="u1")
    save_brief(store.ws, typed, actor="u1", reason="Start")
    return typed


def test_a_scenario_the_projection_adds_carries_its_arms_code_drafts(tmp_path, monkeypatch):
    """Departure 11 from the note's §3.5: a scenario the projection adds for an arm also carries the arm's route, dose,
    product and population as the drafter's own drafts, so the next draft matches it to that arm in pass 1, not to
    another arm of the study (exit test 31 with the card drafted after the choice)."""
    store = _food_room(tmp_path, monkeypatch)                       # EX-01: A (REF) and B (TEST), oral, 100 mg
    typed = _as_only(store)                                         # Start's S0 and S1, both A's product, no studies
    view = room_view(store)                                         # the route's read, before the append
    row = store.decide("food:EX-01", "fed", by="u2", reason="the protocol says fed")
    assert project_decision(store, view, row) == ["scenarios[2].food_state"]     # A's S1 already fed; B's added
    head, view = _head(store.ws), room_view(store)
    assert head.groups["scenarios"][:2] == typed.groups["scenarios"]
    basis = basis_from_view(view)
    decided = decided_food(basis.arms, basis.decisions)
    wanted = wanted_scenarios(basis.arms, decided=decided)
    (b,) = [w for w in wanted if w["product"][0] == TEST]
    drafts = {k: v for k, v in b.items() if k not in ("food_state", "studies")}
    assert set(drafts) >= {"route", "dose", "product"}
    for key, (value, cites) in drafts.items():                      # what the drafter would write there
        record = head.get(f"scenarios[2].{key}")
        assert (record.value, record.status, record.by, record.citations, record.decision) == (value, DRAFTED, CODE, cites, None)
    assert _food(head, 2)[:5] + (_food(head, 2)[6],) == ("fed", EDITED, "u2", decided["EX-01"], "food:EX-01", ["EX-01"])
    again, drafted, _kept = draft_from_room(head, basis)            # the card drafted after the choice
    assert len(again.groups["scenarios"]) == 3 and not [p for p in drafted if p.startswith("scenarios[2].")]
    assert match(again, wanted, decided=decided) == [1, 2]          # A on S1, B on the added one
    assert pending(again, view) == ()


def _project(path, brief: ProjectBrief) -> tuple[Workspace, DataRoomStore]:
    """A project on files whose brief is `brief` (saved by u1), and its Data room."""
    path.mkdir(parents=True, exist_ok=True)
    ws = Workspace(FileProjectStore(path), "t1", "p1")
    save_brief(ws, brief, actor="u1", reason="Start")
    return ws, DataRoomStore(ws)


def _decide(monkeypatch, store: DataRoomStore, spec: dict, decision: str, chosen: str, *, by: str = "u2") -> list[str]:
    """The decide route: the room read, the row appended, then the projection given that read (`_live`: the read inside
    the brief lock is the hand-built room under the store's rows)."""
    before = _live(monkeypatch, store, **spec)
    row = store.decide(decision, chosen, by=by, reason="the protocol")
    return project_decision(store, before, row)


def _shown(ws: Workspace, store: DataRoomStore, spec: dict) -> tuple[dict, DataRoomView, dict[str, NeedItem]]:
    """What Needs you shows, as the route reads it: the rows, then the room under them, then the items by id."""
    read = store.decisions()
    view = _view(**spec, rows=read)
    head = _head(ws)
    return read, view, {i.id: i for i in need_items(pending(head, view), head, view)}


def _click(ws: Workspace, store: DataRoomStore, spec: dict, item_id: str, take: str, *, by: str = "u1") -> list[str]:
    """A click on an item as it is shown, asking for the value it shows."""
    read, view, items = _shown(ws, store, spec)
    item = items[item_id]
    return settle(store, view, read, decision=item.decision, take=take, path=item.path, seen=item.seen,
                  value=_asks(item, take), by=by)


def _drafted(brief: ProjectBrief, i: int, *, product: str, dose: float = 100.0, food: str = "fasted",
             cites: tuple[Citation, ...] = (MEALS,)) -> ProjectBrief:
    """Scenario i as the room's drafter left it before P6: oral, `dose`, `product` and `food`, each DRAFTED by `CODE`, the
    food citing `cites`; no studies."""
    for sub, value, cited in (("route", "oral", ()), ("dose", dose, ()), ("product", product, ()), ("food_state", food, cites)):
        brief = agent_set(brief, f"scenarios[{i}].{sub}", value=value, unit=None, citations=cited, status=DRAFTED,
                          confidence=None, by=CODE)
    return brief


def _food(brief: ProjectBrief, i: int) -> tuple:
    """Scenario i's food and studies as the record holds them, without the times."""
    r = brief.get(f"scenarios[{i}].food_state")
    return r.value, r.status, r.by, r.citations, r.decision, r.note, brief.get(f"scenarios[{i}].studies").value


# --- exit test 11: round 9, a food decision never writes another study's stated food ---------------------------------

P = REF                                         # round 9's one product
ROUND9 = [("A", "T", P, 100.0), ("B", "T", P, 100.0)]
A_SAID = chip_citation(Chip(file="A synopsis.pdf", sha256="e" * 64, part="p1", line=1, text="A fasted"))
C_SAID = chip_citation(Chip(file="C synopsis.pdf", sha256="e" * 64, part="p1", line=1, text="C fasted"))
EMPTY = empty_brief("Exampleamide", by="u1")


def _r9_the_rooms_draft_first(tmp_path, monkeypatch):
    spec = {"arms": ROUND9, "stated": {"A": "fasted"}}            # A fasted by a file; B undecided
    drafted, _d, _k = draft_from_room(EMPTY, basis_from_view(_view(**spec)))
    assert [drafted.get(f"scenarios[{i}].studies").value for i in (0, 1)] == [["A"], ["B"]]
    assert drafted.get(F0).citations == (A_SAID,) and drafted.get(F1).value == "fasted"
    ws, store = _project(tmp_path, drafted)
    assert _decide(monkeypatch, store, spec, "food:B", "fed") == [F1]
    head = _head(ws)
    assert head.groups["scenarios"][0] == drafted.groups["scenarios"][0]          # S_A unchanged
    assert _food(head, 1)[:5] == ("fed", EDITED, "u2", (chip_citation(Chip(file="B synopsis.pdf", sha256="d" * 64, part="p1",
                                                                            line=2, text="meals of B")),), "food:B")


def _r9_one_scenario_before_p6(tmp_path, monkeypatch):
    spec = {"arms": ROUND9, "stated": {"A": "fasted"}}
    before = _drafted(EMPTY, 0, product=P, cites=(A_SAID,))       # the twin A and B drafted before P6, A's quote
    ws, store = _project(tmp_path, before)
    assert _decide(monkeypatch, store, spec, "food:B", "fed") == [F1]
    head = _head(ws)
    assert head.groups["scenarios"][0] == before.groups["scenarios"][0]           # fasted, A's quote, DRAFTED
    assert _food(head, 1)[:2] + _food(head, 1)[4:5] + _food(head, 1)[6:] == ("fed", EDITED, "food:B", ["B"])
    assert len(head.groups["scenarios"]) == 2


def _r9_two_scenarios(tmp_path, monkeypatch):
    spec = {"arms": ROUND9, "stated": {"A": "fasted"}}
    start = agent_set(_start_draft(EMPTY), "scenarios[0].dose", value=50.0, unit=None, citations=(), status=DRAFTED,
                      confidence=None, by="code:start-reading")
    start = edit_field(start, "scenarios[0].dose", value=100.0, status=EDITED, by="u1")      # a person: A's dose
    before = _drafted(start, 1, product=P, cites=(A_SAID,))       # A's own draft from before P6, which B's arm also fits
    ws, store = _project(tmp_path, before)
    assert _decide(monkeypatch, store, spec, "food:B", "fed") == [F2]
    head = _head(ws)
    assert head.groups["scenarios"][:2] == before.groups["scenarios"]
    assert (_food(head, 2)[0], _food(head, 2)[4], _food(head, 2)[6]) == ("fed", "food:B", ["B"])
    again, _d, _k = draft_from_room(head, basis_from_view(_view(**spec, rows=store.decisions())))
    assert again.get("scenarios[0].studies").value == ["A"]                       # A takes S0 at the next draft
    assert again.get(F1) == before.get(F1) and again.get(F1).citations == (A_SAID,)  # S1 keeps "fasted" and A's quote
    assert len(again.groups["scenarios"]) == 3


def _r9_moved_to_bs_dose(tmp_path, monkeypatch):
    spec = {"arms": [("A", "T", P, 100.0), ("B", "T", P, 50.0)], "stated": {"A": "fasted"}}
    before = edit_field(_drafted(EMPTY, 0, product=P, cites=(A_SAID,)), "scenarios[0].dose", value=50.0, status=EDITED,
                        by="u1")                                  # A's draft from before P6, moved to B's dose on Start
    ws, store = _project(tmp_path, before)
    assert _decide(monkeypatch, store, spec, "food:B", "fed") == [F1]
    head = _head(ws)
    assert head.groups["scenarios"][0] == before.groups["scenarios"][0]           # A's "fasted" and quote
    assert (_food(head, 1)[0], _food(head, 1)[4], _food(head, 1)[6]) == ("fed", "food:B", ["B"])


def _r9_one_scenario_of_two_studies(first: str):
    def case(tmp_path, monkeypatch):
        arms = [("A", "T", P, 100.0), ("C", "T", P, 100.0)]
        arms = arms if first == "A" else arms[::-1]
        drafted, _d, _k = draft_from_room(EMPTY, basis_from_view(_view(arms, stated={"A": "fasted", "C": "fasted"})))
        assert drafted.get("scenarios[0].studies").value == ["A", "C"] and len(drafted.groups["scenarios"]) == 1
        assert drafted.get(F0).citations == ((A_SAID,) if first == "A" else (C_SAID,))
        spec = {"arms": arms, "stated": {"A": "fasted"}}          # C's statement left the reading: C is decided
        added = {}
        for how in ("decide", "alone"):
            ws, store = _project(tmp_path / how, drafted)
            if how == "decide":
                assert _decide(monkeypatch, store, spec, "food:C", "fed") == [F1]
                head = _head(ws)
            else:                                                 # chosen by store.decide alone: [Apply] shows
                store.decide("food:C", "fed", by="u2", reason="the protocol")
                _read, view, items = _shown(ws, store, spec)
                assert [(i.id, i.kind) for i in items.values()] == [("brief:food:C", "not_in_brief")]
                written = write(drafted, pending(drafted, view))
                head, paths = written.brief, written.paths
                assert paths == [F1]
            assert head.get(F0) == drafted.get(F0) and (_food(head, 1)[0], _food(head, 1)[6]) == ("fed", ["C"])
            added[how] = _food(head, 1)
            again, _d, _k = draft_from_room(head, basis_from_view(_view(**spec, rows=store.decisions())))
            assert (again.get("scenarios[0].studies").value, again.get(F0).value) == (["A"], "fasted")
            if first == "A":                                      # §9, point 6: the quote holds only where A came first
                assert again.get(F0).citations == (A_SAID,)
            assert len(again.groups["scenarios"]) == 2 and again.get(F1) == head.get(F1)
        assert added["decide"] == added["alone"]                  # write adds the same scenario
    return case


def _r9_both_statements_removed(tmp_path, monkeypatch):
    arms = [("A", "T", P, 100.0), ("C", "T", P, 100.0)]
    drafted, _d, _k = draft_from_room(EMPTY, basis_from_view(_view(arms, stated={"A": "fasted", "C": "fasted"})))
    assert drafted.get(F0).citations == (A_SAID,)
    spec = {"arms": arms}                                         # neither states its food now: both decided
    ws, store = _project(tmp_path, drafted)
    store.decide("food:A", "fasted", by="u2", reason="the protocol")
    store.decide("food:C", "fed", by="u3", reason="the protocol")
    assert _click(ws, store, spec, "brief:food:A", "apply") == [F1]
    assert _click(ws, store, spec, "brief:food:C", "apply") == [F2]
    head, version = _head(ws), ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert (_food(head, 1)[2], _food(head, 2)[2], version.created_by) == ("u1", "u1", "u1")     # as the clicker
    assert "the protocol; chosen by u3 at " in _food(head, 2)[5] and _food(head, 2)[5].endswith(", applied by u1")
    assert version.reason.startswith("applied in Needs you: the Data room's decision food:C: Fed, chosen by u3 at ")
    assert (_food(head, 1)[0], _food(head, 1)[4], _food(head, 1)[6]) == ("fasted", "food:A", ["A"])
    assert (_food(head, 2)[0], _food(head, 2)[4], _food(head, 2)[6]) == ("fed", "food:C", ["C"])
    assert head.groups["scenarios"][0] == drafted.groups["scenarios"][0]
    assert pending(head, _view(**spec, rows=store.decisions())) == ()
    assert "Scenario 1: food state: confirm the draft, or change it" in start_problems(head)


ROUND9_CASES = {
    "the room's draft first (P6)": _r9_the_rooms_draft_first,
    "one scenario drafted before P6, citing A's quote": _r9_one_scenario_before_p6,
    "Start's scenario at A's dose and A's draft from before P6": _r9_two_scenarios,
    "A's draft from before P6 moved to B's dose": _r9_moved_to_bs_dose,
    "A and C in one scenario, C's statement removed, A first": _r9_one_scenario_of_two_studies("A"),
    "A and C in one scenario, C's statement removed, C first": _r9_one_scenario_of_two_studies("C"),
    "both statements removed, A fasted and C fed": _r9_both_statements_removed,
}


@pytest.mark.parametrize("case", list(ROUND9_CASES))
def test_a_food_decision_never_writes_another_studys_stated_food(tmp_path, monkeypatch, case):
    ROUND9_CASES[case](tmp_path, monkeypatch)


# --- exit test 33: a fed arm keeps its own food ----------------------------------------------------------------------

ONE = [("EX-01", "A", REF, 100.0), ("EX-01", "B", REF, 100.0)]       # A and B on one product, route and dose
MEAL = {"meal_at_dose": {"EX-01"}}


def _dosed(monkeypatch, doses: dict[str, float]) -> None:
    """The named arms at their own doses. The room reads one dose per study (`room_basis.arms_of`), so arms of one study
    at two doses are given here, to the drafter's basis and to `place` alike."""
    real = room_basis.arms_of

    def arms(view: DataRoomView):
        return [a.model_copy(update={"dose": a.dose.model_copy(update={"value": doses[a.treatment],
                                                                         "text": f"{doses[a.treatment]:g}"})})
                if a.treatment in doses and a.dose is not None else a for a in real(view)]

    monkeypatch.setattr(room_basis, "arms_of", arms)
    monkeypatch.setattr("modeler_project.room_decisions.arms_of", arms)


def _named(store: DataRoomStore, food: str = "fasted") -> None:
    """The choices, by store.decide alone: `food` by u2, and B named fed by u3."""
    store.decide("food:EX-01", food, by="u2", reason="the protocol")
    store.decide("fed-arm:EX-01", "B", by="u3", reason="the protocol says B was fed")


def _rooms_draft(ws: Workspace, store: DataRoomStore, spec: dict) -> ProjectBrief:
    """The room's draft under the store's choices, saved."""
    drafted, _d, _k = draft_from_room(_head(ws), basis_from_view(_view(**spec, rows=store.decisions())))
    save_brief(ws, drafted, actor="u1", reason="drafted from the Data room")
    return drafted


def _fa_one_product(tmp_path, monkeypatch):
    view = _view(ONE, **MEAL, rows={**_row("food:EX-01", "fasted"), **_row("fed-arm:EX-01", "B", by="u3")})
    assert {a.treatment: a.food.value for a in arms_of(view)} == {"A": "fasted", "B": "fed"}
    drafted, _d, _k = draft_from_room(EMPTY, basis_from_view(view))
    assert [(drafted.get(f).value, drafted.get(f).by) for f in (F0, F1)] == [("fasted", CODE), ("fed", CODE)]
    (pick,) = picks(view)
    placed = place(drafted, pick, view)
    assert [p.path for p in placed] == [F0]                       # B's scenario: no placement
    (item,) = need_items(placed, drafted, view)
    assert (item.kind, item.detail) == ("not_in_brief", "It sets Scenario 1: food state")     # and no item for B
    after = write(drafted, placed).brief
    assert _food(after, 0)[:2] + _food(after, 0)[4:5] == ("fasted", CONFIRMED, "food:EX-01")
    assert after.get(F1) == drafted.get(F1) and pending(after, view) == ()


def _fa_the_send(tmp_path, monkeypatch):
    store = _food_room(tmp_path, monkeypatch, meal_times="0 h and 4 h")          # two products
    ws = store.ws
    row = store.decide("food:EX-01", "fasted", by="u2", reason="as suggested")
    store.decide("fed-arm:EX-01", "B", by="u3", reason="the protocol says B was fed")
    view = room_view(store)
    assert {a.treatment: a.food.value for a in arms_of(view)} == {"A": "fasted", "B": "fed"}
    drafted, _d, _k = draft_from_room(EMPTY, basis_from_view(view))
    save_brief(ws, drafted, actor="u1", reason="drafted from the Data room")
    (pick,) = picks(view)
    assert [p.path for p in place(drafted, pick, view)] == [F0]
    assert project_decision(store, view, row) == [F0]
    head = _head(ws)
    assert _food(head, 0)[:3] + _food(head, 0)[4:5] == ("fasted", CONFIRMED, "u2", "food:EX-01")
    assert head.get(F1) == drafted.get(F1) and (head.get(F1).value, head.get(F1).status) == ("fed", DRAFTED)
    assert need_items(pending(head, view), head, view) == ()
    sent = {d.study["study_id"]: d.study["food_state"] for d in plan_publication(view, by="u1").datasets}
    assert (sent["EX-01-A"], sent["EX-01-B"]) == ("fasted", "fed")


def _fa_toggled(doses: dict[str, float] | None):
    def case(tmp_path, monkeypatch):
        if doses:
            _dosed(monkeypatch, doses)
        spec = {"arms": ONE if doses else ARMS, **MEAL}
        ws, store = _project(tmp_path, EMPTY)
        _named(store)
        drafted = _rooms_draft(ws, store, spec)
        assert (drafted.get(F1).value, drafted.get(F1).by) == ("fed", CODE)    # B's scenario: the room's fed draft
        for chosen in ("fed", "fasted", "fed"):
            _decide(monkeypatch, store, spec, "food:EX-01", chosen)
            items = _shown(ws, store, spec)[2]
            head = _head(ws)
            assert not [i for i in items.values() if i.kind == "not_in_brief"], chosen
            assert head.get(F0).value == chosen
            assert (head.get(F1).value, head.get(F1).by) != ("fasted", "u2"), chosen
    return case


def _fa_keep_starts_fed(tmp_path, monkeypatch):
    spec = {"arms": ARMS, **MEAL}
    ws, store = _project(tmp_path, EMPTY)
    _named(store)
    mine = edit_field(_rooms_draft(ws, store, spec), F0, value="fed", status=EDITED, by="u1")   # a person's fed on A's
    save_brief(ws, mine, actor="u1", reason="Start")
    read, view, items = _shown(ws, store, spec)
    assert list(items) == [f"brief:food:EX-01:{F0}"] and items[f"brief:food:EX-01:{F0}"].takes == ("room", "start")
    item = items[f"brief:food:EX-01:{F0}"]
    assert settle(store, view, read, decision="food:EX-01", take="start", path=F0, seen=item.seen, value=_asks(item, "start"),
                  by="u1") == [F1]
    made = store.decisions()["food:EX-01"]
    assert (made["chosen"], made["by"]) == ("fed", "u1")
    assert made["reason"].startswith("kept Start's value: fed, set by u1 at ")
    head = _head(ws)
    assert head.get(F0) == mine.get(F0) and _food(head, 1)[:3] + _food(head, 1)[4:5] == ("fed", CONFIRMED, "u1", "food:EX-01")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).reason.startswith(
        "Start's value kept, in Needs you: the Data room's decision food:EX-01: Fed, chosen by u1 at ")
    assert pending(head, _view(**spec, rows=store.decisions())) == ()


def _fa_keep_starts_fasted_refused(tmp_path, monkeypatch):
    spec = {"arms": ARMS, **MEAL}
    ws, store = _project(tmp_path, EMPTY)
    _named(store, food="fed")
    mine = edit_field(_rooms_draft(ws, store, spec), F0, value="fasted", status=EDITED, by="u1")
    save_brief(ws, mine, actor="u1", reason="Start")
    read, view, items = _shown(ws, store, spec)
    item = items[f"brief:food:EX-01:{F0}"]
    assert item.takes == ("room",)
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    with pytest.raises(SettleRefused, match="not offered"):
        settle(store, view, read, decision="food:EX-01", take="start", path=F0, seen=item.seen, value=_asks(item, "start"),
               by="u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version and store.decisions() == read


def _fa_named_after_the_projection(second: bool):
    def case(tmp_path, monkeypatch):
        spec = {"arms": ARMS, **MEAL}
        specs = [(["EX-01"], REF, "room"), (["EX-01"], TEST, "room")] + ([(["EX-01"], TEST, "room")] if second else [])
        ws, store = _project(tmp_path, _scenarios(*specs))
        bs = [F1, F2] if second else [F1]                         # B's scenarios
        assert _decide(monkeypatch, store, spec, "food:EX-01", "fasted") == [F0, *bs]   # before B was named
        store.decide("fed-arm:EX-01", "B", by="u3", reason="the protocol says B was fed")    # alone: no projection
        _read, view, items = _shown(ws, store, spec)
        assert list(items) == [f"brief:food:EX-01:{p}" for p in bs]
        for item in items.values():
            assert (item.kind, item.takes) == ("two_values", ("room",))
            assert [(v.side, v.value, v.by) for v in item.values] == [("start", "fasted", "u2"), ("room", "fed", "u3")]
        # `write` of such a placement records the named arm's fed, with no citations and no decision id
        (p,) = [p for p in pending(_head(ws), view) if p.path == F1]
        assert p.fed_arm is not None and p.citations is None and p.stamp
        written = write(_head(ws), (p.model_copy(update={"state": "write", "status": EDITED}),), by="u1").brief
        assert _food(written, 1)[:5] == ("fed", EDITED, "u1", (), None)
        for path in bs:
            assert _brief_apart(ws, view)                         # the send is refused until the click
            read, shown, items = _shown(ws, store, spec)
            item = items[f"brief:food:EX-01:{path}"]
            clicked = {"decision": item.decision, "take": "room", "path": path, "seen": item.seen,
                       "value": _asks(item, "room")}
            assert settle(store, shown, read, **clicked, by="u1") == [path]
            head, version = _head(ws), ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
            # a double click: done, though no placement is left there (departure 14), and nothing more is written
            assert settle(store, shown, read, **clicked, by="u1") == []
            assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version.version
            fed, status, by, cites, decision, note, studies = _food(head, parse_path(path)[1])
            assert (fed, status, by, cites, decision, studies) == ("fed", EDITED, "u1", (), None, ["EX-01"])
            assert note.startswith("the Data room's decision “A meal at dosing in EX-01”: Treatment B was dosed fed; "
                                   "the protocol says B was fed; chosen by u3 at ")
            assert ", applied by u1; Start had fasted, set by u2 at " in note
            assert version.reason.startswith("the room's value over Start's, in Needs you: the Data room's decision "
                                             "fed-arm:EX-01: Treatment B was dosed fed, chosen by u3 at ")
            assert "food:EX-01" not in version.reason and version.created_by == "u1"
        assert _brief_apart(ws, view) == []
    return case


def _fa_before_p6(tmp_path, monkeypatch):
    spec = {"arms": ARMS, **MEAL}
    before = _drafted(_drafted(EMPTY, 0, product=REF), 1, product=TEST)          # A's and B's "fasted", no studies
    ws, store = _project(tmp_path, before)
    _named(store)
    _read, view, items = _shown(ws, store, spec)
    assert [(i.id, i.detail) for i in items.values()] == [("brief:food:EX-01", "It sets Scenario 1: food state")]
    assert _click(ws, store, spec, "brief:food:EX-01", "apply") == [F0]           # S0 only
    head = _head(ws)
    assert (_food(head, 0)[0], _food(head, 0)[1], _food(head, 0)[6]) == ("fasted", CONFIRMED, ["EX-01"])
    assert head.groups["scenarios"][1] == before.groups["scenarios"][1]
    again, _d, _k = draft_from_room(head, basis_from_view(view))
    assert (again.get(F1).value, again.get(F1).status) == ("fed", DRAFTED) and len(again.groups["scenarios"]) == 2


def _fa_four_drafts(doses: dict[str, float] | None):
    def case(tmp_path, monkeypatch):
        if doses:
            _dosed(monkeypatch, doses)
        spec = {"arms": ONE if doses else ARMS, **MEAL}
        b = (REF, doses["B"]) if doses else (TEST, 100.0)
        before = EMPTY                                            # drafted before P6 under fed, then fasted with B named
        for i, (product, dose, food) in enumerate(((REF, 100.0, "fed"), (*b, "fed"), (REF, 100.0, "fasted"), (*b, "fasted"))):
            before = _drafted(before, i, product=product, dose=dose, food=food)
        ws, store = _project(tmp_path, before)
        _named(store)
        assert _click(ws, store, spec, "brief:food:EX-01", "apply") == [F0, F2]   # A's two, never B's "fasted"
        head = _head(ws)
        assert [(_food(head, i)[0], _food(head, i)[1], _food(head, i)[4], _food(head, i)[6]) for i in (0, 2)] == [
            ("fasted", EDITED, "food:EX-01", ["EX-01"]), ("fasted", CONFIRMED, "food:EX-01", ["EX-01"])]
        assert [head.groups["scenarios"][i] for i in (1, 3)] == [before.groups["scenarios"][i] for i in (1, 3)]
        _read, view, items = _shown(ws, store, spec)
        assert items == {} and pending(head, view) == ()
        again, _d, _k = draft_from_room(head, basis_from_view(view))
        assert (again.get("scenarios[1].studies").value, again.get(F1).value) == (["EX-01"], "fed")   # B's fed draft
        assert [again.get(f) for f in (F0, F2, F3)] == [head.get(f) for f in (F0, F2, F3)]          # not A's other one
        assert len(again.groups["scenarios"]) == 4 and pending(again, view) == ()
        assert "Scenario 4: food state: confirm the draft, or change it" in start_problems(again)
    return case


def _fa_the_only_arm_named(tmp_path, monkeypatch):
    spec = {"arms": [("EX-01", "B", TEST, 100.0)], **MEAL}
    before = _drafted(EMPTY, 0, product=TEST)                     # its "fasted" from before P6, citing the meal chip
    ws, store = _project(tmp_path, before)
    store.decide("fed-arm:EX-01", "B", by="u3", reason="the protocol says B was fed")
    assert _decide(monkeypatch, store, spec, "food:EX-01", "fasted") == []    # nothing in the decider's name
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == 1
    _read, view, items = _shown(ws, store, spec)
    assert items == {} and pending(before, view) == ()
    arms = arms_of(view)
    decided = decided_food(arms, view.decisions)
    assert decided == {"EX-01": ()}
    assert match(before, wanted_scenarios(arms, decided=decided), decided=decided) == [None]   # another study's draft
    again, _d, _k = draft_from_room(before, basis_from_view(view))
    assert again.get(F0) == before.get(F0) and len(again.groups["scenarios"]) == 2
    assert (again.get(F1).value, again.get(F1).status, again.get("scenarios[1].studies").value) == ("fed", DRAFTED, ["EX-01"])
    assert "Scenario 1: food state: confirm the draft, or change it" in start_problems(again)


FED_ARM_CASES = {
    "A and B on one product, route and dose": _fa_one_product,
    "the send (two products)": _fa_the_send,
    "toggled fed, fasted, fed: two products": _fa_toggled(None),
    "toggled fed, fasted, fed: one product at two doses": _fa_toggled({"B": 50.0}),
    "a person's fed on A's scenario against fasted": _fa_keep_starts_fed,
    "a person's fasted on A's scenario against fed": _fa_keep_starts_fasted_refused,
    "B's scenario projected fasted before B was named": _fa_named_after_the_projection(False),
    "B's two scenarios projected fasted before B was named": _fa_named_after_the_projection(True),
    "a brief drafted before P6": _fa_before_p6,
    "the four drafts before P6: two products": _fa_four_drafts(None),
    "the four drafts before P6: one product at two doses": _fa_four_drafts({"B": 50.0}),
    "a study whose only arm is named": _fa_the_only_arm_named,
}


@pytest.mark.parametrize("case", list(FED_ARM_CASES))
def test_a_fed_arm_keeps_its_own_food(tmp_path, monkeypatch, case):
    FED_ARM_CASES[case](tmp_path, monkeypatch)


# --- §5: a decide landing between the route's read and the click's lock ---------------------------------------------


def test_a_click_is_refused_after_a_decide_of_any_id_since_its_read(tmp_path, monkeypatch):
    spec = {"arms": ARMS, **MEAL}
    before = _drafted(_drafted(EMPTY, 0, product=REF), 1, product=TEST)          # A's and B's "fasted", no studies
    ws, store = _project(tmp_path, before)
    store.decide("food:EX-01", "fasted", by="u2", reason="the protocol")
    read, view, items = _shown(ws, store, spec)
    item = items["brief:food:EX-01"]
    assert item.detail == "It sets Scenario 1: food state, Scenario 2: food state"   # no arm named yet: both
    store.decide("fed-arm:EX-01", "B", by="u3", reason="the protocol says B was fed")  # lands before the click's lock
    with pytest.raises(SettleRefused, match="changed since it was shown"):            # the item it shows is unchanged
        settle(store, view, read, decision="food:EX-01", take="apply", path="", seen=item.seen, value=_asks(item, "apply"),
               by="u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == 1
    assert _click(ws, store, spec, "brief:food:EX-01", "apply") == [F0]           # read again: B's "fasted" is not written


def test_a_click_on_a_removed_scenarios_item_is_refused(tmp_path):
    # departure 12 (ruling R-T10a): an item whose scenario was removed since it was shown is neither settled nor a double
    # click, so the click is refused, also when nothing moved onto its index
    spec = {"arms": ARMS}
    brief = _scenarios((["EX-01"], REF, "room"), (["EX-01"], TEST, "room"))
    for f in (F0, F1):
        brief = edit_field(brief, f, value="fed", status=EDITED, by="u1")           # a person's fed on A's and on B's
    ws, store = _project(tmp_path, brief)
    store.decide("food:EX-01", "fasted", by="u2", reason="the protocol")
    read, view, items = _shown(ws, store, spec)
    assert set(items) == {f"brief:food:EX-01:{F0}", f"brief:food:EX-01:{F1}"}
    item = items[f"brief:food:EX-01:{F1}"]                                          # B's
    save_brief(ws, remove_item(_head(ws), "scenarios", 0), actor="u1", reason="not a study of this question")
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
        settle(store, view, read, decision="food:EX-01", take="room", path=F1, seen=item.seen, value=_asks(item, "room"),
               by="u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version and store.decisions() == read
    # a path that is no brief field: nothing there was settled to the click's value (the owner's point 2; it was 200)
    for wrong in ("scenarios[0].nope", "scenarios[x].food_state", "no.such.field"):
        with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
            settle(store, view, read, decision="food:EX-01", take="room", path=wrong, seen=item.seen,
                   value=_asks(item, "room"), by="u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version and store.decisions() == read
    assert f"brief:food:EX-01:{F1}" not in _shown(ws, store, spec)[2]
    assert _click(ws, store, spec, f"brief:food:EX-01:{F0}", "room") == [F0]       # B's item at its new index settles


def test_keep_starts_writes_nothing_after_a_decide_that_landed_in_between(tmp_path, monkeypatch):
    spec = {"arms": ARMS, **MEAL}
    ws, store = _project(tmp_path, EMPTY)
    _named(store)
    mine = edit_field(_rooms_draft(ws, store, spec), F0, value="fed", status=EDITED, by="u1")   # a person's fed on A's
    save_brief(ws, mine, actor="u1", reason="Start")
    read, view, items = _shown(ws, store, spec)
    item = items[f"brief:food:EX-01:{F0}"]
    decide, landed = DataRoomStore.decide, []

    def and_another(self, decision_id, chosen, *, by, reason=""):     # u5's decide lands after the click's own append
        row = decide(self, decision_id, chosen, by=by, reason=reason)
        if not landed:
            landed.append(decide(self, "food:EX-01", "fed", by="u5", reason="fed, as the protocol says"))
        return row
    monkeypatch.setattr(DataRoomStore, "decide", and_another)
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    assert settle(store, view, read, decision="food:EX-01", take="start", path=F0, seen=item.seen, value=_asks(item, "start"),
                  by="u1") == []
    assert store.decisions()["food:EX-01"] == landed[0]
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version           # nothing saved in u1's name after it
    before = _live(monkeypatch, store, **spec)
    assert project_decision(store, before, landed[0]) == [F1]                  # u5's own route, in u5's name
    head, latest = _head(ws), ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert head.get(F0) == mine.get(F0)                                         # the clicked field keeps Start's fed
    assert _food(head, 1)[:3] + _food(head, 1)[4:5] == ("fed", CONFIRMED, "u5", "food:EX-01") and latest.created_by == "u5"


# --- code review of P6: [Keep Start's] on food places the choice as the decide of the same value does ---------------


def _keep_or_decide(path, monkeypatch, bs: str, how: str) -> tuple[list[str], Workspace, DataRoomStore]:
    """The assembled room with a meal at dosing, fasted chosen by u2 and B named fed by u3, and the brief's A scenario
    holding a person's fed (`bs`, B's scenario: "draft" the room's fed draft, "projected" fasted projected before B was
    named). Then fed by u1 from that state: [Keep Start's] on A's item as the route reads it (`how="start"`), or a decide
    projected from the route's read (`how="decide"`). Returns the paths written."""
    path.mkdir(parents=True, exist_ok=True)
    store = _food_room(path, monkeypatch, meal_times="0 h and 4 h")
    ws = store.ws
    if bs == "draft":
        _named(store)                                             # drafted after B was named: B's scenario fed
        save_brief(ws, draft_from_room(EMPTY, basis_from_view(room_view(store)))[0], actor="u1", reason="drafted")
    else:                                                         # drafted, then fasted projected on both, then B named
        save_brief(ws, draft_from_room(EMPTY, basis_from_view(room_view(store)))[0], actor="u1", reason="drafted")
        view = room_view(store)
        assert project_decision(store, view, store.decide("food:EX-01", "fasted", by="u2", reason="the protocol")) == [F0, F1]
        store.decide("fed-arm:EX-01", "B", by="u3", reason="the protocol says B was fed")
    save_brief(ws, edit_field(_head(ws), F0, value="fed", status=EDITED, by="u1"), actor="u1", reason="Start")
    read, view = store.decisions(), room_view(store)              # the route's read: it names B fed
    head = _head(ws)
    items = {i.id: i for i in need_items(pending(head, view), head, view)}
    item = items[f"brief:food:EX-01:{F0}"]
    assert item.takes == ("room", "start") and {a.treatment: a.food.value for a in arms_of(view)} == {"A": "fasted", "B": "fed"}
    if how == "start":
        kept = settle(store, view, read, decision="food:EX-01", take="start", path=F0, seen=item.seen,
                      value=_asks(item, "start"), by="u1")
        return kept, ws, store
    return project_decision(store, view, store.decide("food:EX-01", "fed", by="u1", reason="the protocol")), ws, store


@pytest.mark.req("T-41", "T-47")
@pytest.mark.parametrize("bs", ["draft", "projected"])
def test_keep_starts_on_food_leaves_the_brief_and_needs_you_as_the_decide_does(tmp_path, monkeypatch, bs):
    def shape(ws: Workspace, store: DataRoomStore) -> tuple:
        head, view = _head(ws), room_view(store)
        scenarios = [{sub: (r.value, r.status, r.by, r.citations, r.decision) for sub, r in s.items()}
                     for s in head.groups["scenarios"]]
        open_ = [(i.id, i.kind, i.takes, [(v.side, v.value) for v in i.values])
                 for i in need_items(pending(head, view), head, view)]
        return scenarios, open_

    kept, ws_k, store_k = _keep_or_decide(tmp_path / "start", monkeypatch, bs, "start")
    decided, ws_d, store_d = _keep_or_decide(tmp_path / "decide", monkeypatch, bs, "decide")
    assert kept == decided == [F1]                                # A's is Start's fed; B's is set fed
    assert shape(ws_k, store_k) == shape(ws_d, store_d)
    assert shape(ws_k, store_k)[1] == []


# --- the owner's decisions on P6's PR (2026-12-04), point 1: each brief version has one writer -----------------------


def _changes(ws: Workspace, after: int) -> list[tuple[ArtifactVersion, dict[str, FieldRecord]]]:
    """Each brief version after version `after`, with the records it changed: every field and every group item's
    sub-record that is new or differs from the version before's, by path."""
    def records(version: ArtifactVersion) -> dict[str, FieldRecord]:
        brief = ProjectBrief.from_content(version.content)
        return {**brief.fields, **{f"{group}[{i}].{sub}": r for group, items in brief.groups.items()
                                   for i, item in enumerate(items) for sub, r in item.items()}}

    out: list[tuple[ArtifactVersion, dict[str, FieldRecord]]] = []
    for prev, v in pairwise(ws.versions(ArtifactKind.BRIEF, BRIEF_ID)):
        if v.version > after:
            before = records(prev)
            out.append((v, {path: r for path, r in records(v).items() if before.get(path) != r}))
    return out


def _writers(ws: Workspace, after: int) -> list[tuple[str, set[str]]]:
    """Each brief version after version `after`: its `created_by`, and the `by` of every record it changed."""
    return [(v.created_by, {r.by for r in changed.values()}) for v, changed in _changes(ws, after)]


AHEAD = "drafted by code for the Data room, ahead of {}'s version: "


@pytest.mark.req("T-41")
def test_each_brief_version_has_one_writer(tmp_path, monkeypatch):
    # the owner's point 1: code's records (a scenario's studies, an added scenario's arm drafts) are saved as a version of
    # their own, `code:data-room`'s, ahead of the person's, inside the same brief lock; the data plan follows the person's
    # (a) B's scenario added by u2's fed decide (test_a_scenario_the_projection_adds_carries_its_arms_code_drafts' setup)
    (tmp_path / "a").mkdir()
    store = _food_room(tmp_path / "a", monkeypatch)
    ws = store.ws
    _as_only(store)                                                 # version 1, by u1: B has no scenario
    view = room_view(store)
    assert project_decision(store, view, store.decide("food:EX-01", "fed", by="u2", reason="the protocol says fed")) == [F2]
    assert _writers(ws, 1) == [(CODE, {CODE}), ("u2", {"u2"})]
    (code, drafted), (mine, written) = _changes(ws, 1)
    assert {p.removeprefix("scenarios[2].") for p in drafted} >= {"studies", "route", "dose", "product"}
    assert all(p.startswith("scenarios[2].") and p != F2 for p in drafted) and list(written) == [F2]
    named = code.reason.removeprefix(AHEAD.format("u2")).split(", ")
    assert code.reason.startswith(AHEAD.format("u2")) and "scenarios[2].studies" in named and set(named) == set(drafted)
    assert mine.reason.startswith("the Data room's decision food:EX-01: Fed, chosen by u2 at ")
    plans = ws.versions(ArtifactKind.REQUIREMENTS, "main")
    assert [(p.created_by, p.derived_from) for p in plans] == [("u2", (mine.ref,))]    # derived once, from u2's version

    # (b) two adds in one write: a brief with no scenario for either arm (its S0 intravenous, 5 mg: no arm's)
    spec = {"arms": ARMS}
    typed = EMPTY
    for sub, value in (("route", "iv_infusion"), ("dose", 5)):
        typed = edit_field(typed, f"scenarios[0].{sub}", value=value, status=EDITED, by="u1")
    ws, store = _project(tmp_path / "b", typed)
    assert _decide(monkeypatch, store, spec, "food:EX-01", "fasted") == [F1, F2]
    assert _writers(ws, 1) == [(CODE, {CODE}), ("u2", {"u2"})]
    (code, drafted), (mine, written) = _changes(ws, 1)
    view = _view(**spec, rows=store.decisions())
    adds = [p for p in place(typed, picks(view)[0], view) if p.add]
    assert len(adds) == 2 and list(written) == [F1, F2]               # each food at the index its add got
    code_brief, mine_brief = ProjectBrief.from_content(code.content), ProjectBrief.from_content(mine.content)
    for i, p in enumerate(adds, start=1):
        assert code_brief.get(f"scenarios[{i}].studies").value == ["EX-01"] and f"scenarios[{i}].studies" in drafted
        assert all(code_brief.get(f"scenarios[{i}].{k}").value == v for k, (v, _c) in p.draft.items())
        assert code_brief.get(f"scenarios[{i}].food_state").status is FieldStatus.MISSING
        assert _food(mine_brief, i)[:3] + _food(mine_brief, i)[4:5] == ("fasted", EDITED, "u2", "food:EX-01")
    assert [code_brief.get(f"scenarios[{i}].product").value for i in (1, 2)] == [REF, TEST]      # A's, then B's
    assert set(code.reason.removeprefix(AHEAD.format("u2")).split(", ")) == set(drafted)

    # (c) [Apply] on a choice made before P6, over a scenario with no studies that pass 4 gives the arm (`set_studies`)
    spec = {"arms": [("EX-01", "A", REF, 100.0)]}
    ws, store = _project(tmp_path / "c", _drafted(EMPTY, 0, product=REF))
    store.decide("food:EX-01", "fasted", by="u2", reason="the protocol")              # alone: not projected
    _read, view, _items = _shown(ws, store, spec)
    (p,) = pending(_head(ws), view)
    assert (p.path, p.state, p.set_studies, p.add, p.stamp) == (F0, "write", True, False, True)
    assert _click(ws, store, spec, "brief:food:EX-01", "apply") == [F0]
    assert _writers(ws, 1) == [(CODE, {CODE}), ("u1", {"u1"})]
    (code, drafted), (mine, written) = _changes(ws, 1)
    assert (list(drafted), list(written)) == (["scenarios[0].studies"], [F0])
    assert code.reason == AHEAD.format("u1") + "scenarios[0].studies"
    assert mine.reason.startswith("applied in Needs you: the Data room's decision food:EX-01: Fasted, chosen by u2 at ")

    # (d) the applications decide: no code part, one version by the decider
    ws, store = _project(tmp_path / "d", EMPTY)
    assert _decide(monkeypatch, store, {"arms": [], "question": BOTH}, "applications", "food_effect") == [APP]
    assert _writers(ws, 1) == [("u2", {"u2"})] and list(_changes(ws, 1)[0][1]) == [APP]

    # (e) [Use the room's] on a two-value `set_studies` placement: Start's scenario typed by u1 with no studies and fed, the
    # room's fasted chosen before P6, and the match gives the scenario to the arm
    spec = {"arms": [("EX-01", "A", REF, 100.0)]}
    typed = EMPTY
    for sub, value in (("route", "oral"), ("dose", 100), ("product", REF), ("food_state", "fed")):
        typed = edit_field(typed, f"scenarios[0].{sub}", value=value, status=EDITED, by="u1")
    ws, store = _project(tmp_path / "e", typed)
    store.decide("food:EX-01", "fasted", by="u2", reason="the protocol")              # alone: not projected
    _read, view, _items = _shown(ws, store, spec)
    (p,) = pending(_head(ws), view)
    assert (p.path, p.state, p.set_studies, p.stamp) == (F0, "two_values", True, True)
    assert _click(ws, store, spec, f"brief:food:EX-01:{F0}", "room") == [F0]
    assert _writers(ws, 1) == [(CODE, {CODE}), ("u1", {"u1"})]
    (code, drafted), (mine, written) = _changes(ws, 1)
    assert (list(drafted), list(written)) == (["scenarios[0].studies"], [F0])
    assert code.reason == AHEAD.format("u1") + "scenarios[0].studies"
    assert mine.reason.startswith("the room's value over Start's, in Needs you: the Data room's decision food:EX-01: Fasted")


# --- the owner's decisions on P6's PR (2026-12-04), point 2: a click on a closed item answers by the value it asked for -

TAKEN = [("room", "room"), ("start", "start"), ("room", "start"), ("start", "room")]


def _shown_once(ws: Workspace, store: DataRoomStore) -> tuple[dict, DataRoomView, NeedItem]:
    """The one item Needs you shows, as the route reads it: the rows, then the room, then the item."""
    read, view = store.decisions(), room_view(store)
    head = _head(ws)
    (item,) = need_items(pending(head, view), head, view)
    return read, view, item


@pytest.mark.req("T-47")
@pytest.mark.parametrize("first, second", TAKEN, ids=[f"{a} then {b}" for a, b in TAKEN])
def test_a_click_on_an_item_someone_else_settled_answers_by_the_value(tmp_path, first, second):
    # the owner's point 2: a click on an item someone else already settled answers 200 only if it was settled to the value
    # the click asked for; settled to another value, 409 "changed since it was shown: look again", and nothing is written
    ws, store = _with_two_values(tmp_path)          # Start's APP-05 by u1; the room's food_effect by u2, not projected
    read, view, item = _shown_once(ws, store)       # shown to u2 and to u1 alike
    assert [(v.side, v.value) for v in item.values] == [("start", "APP-05 pharmacogenomics"), ("room", "APP-12 food effect")]
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version

    def click(take: str, by: str) -> list[str]:
        return settle(store, view, read, decision="applications", take=take, path=APP, seen=item.seen,
                      value=_asks(item, take), by=by)

    assert click(first, "u2") == ([APP] if first == "room" else [])     # Keep Start's records the row, writes no field
    after, rows = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version, store.decisions()
    assert after == version + (first == "room") and rows["applications"]["chosen"] == (
        "as-on-start:APP-05" if first == "start" else "food_effect")
    if first == second:
        assert click(second, "u1") == []
    else:
        with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
            click(second, "u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == after     # no brief version from u1
    assert store.decisions() == rows                                    # and no decisions row


@pytest.mark.req("T-47")
def test_a_click_answers_by_the_value_it_asked_for(tmp_path, monkeypatch):
    # the owner's point 2: an open item is clicked for its own side's value; an item no longer open answers 200 only where
    # what it asked for is what the brief now shows and nothing of its decision is open there
    def nothing_written(ws: Workspace, store: DataRoomStore, version: int, rows: dict) -> None:
        assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version and store.decisions() == rows

    # an open item clicked with a value other than its side's; a path that is no brief field (it was 200)
    ws, store = _with_two_values(tmp_path / "open")
    read, view, item = _shown_once(ws, store)
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    for take, path, asked in (("room", APP, _asks(item, "start")), ("start", APP, _asks(item, "room")),
                              ("room", "scenarios[x].food_state", _asks(item, "room"))):
        with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
            settle(store, view, read, decision="applications", take=take, path=path, seen=item.seen, value=asked, by="u1")
        nothing_written(ws, store, version, read)

    # [Use the room's] after a third person set the field on Start to the room's value: settled to it, so 200
    save_brief(ws, edit_field(_head(ws), APP, value=["APP-12 food effect"], status=EDITED, by="u3"), actor="u3",
               reason="Start")
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    assert pending(_head(ws), view) == ()
    assert settle(store, view, read, decision="applications", take="room", path=APP, seen=item.seen,
                  value=_asks(item, "room"), by="u1") == []
    nothing_written(ws, store, version, read)

    # [Apply] by two people on a choice with no projection: the second is 200; 409 when in between a third person's decide
    # of another choice is projected, or a third person sets another value on Start (the item is then two values)
    for between in ("nothing", "another choice", "another Start value"):
        ws = _synthetic(tmp_path / f"apply-{between}")
        store = DataRoomStore(ws)
        save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="Start")
        store.decide("applications", "food_effect", by="u2", reason="the food effect")      # alone: not projected
        read, view, item = _shown_once(ws, store)
        assert (item.id, _asks(item, "apply")) == ("brief:applications", "APP-12 food effect")
        clicked = {"decision": "applications", "take": "apply", "path": "", "seen": item.seen, "value": _asks(item, "apply")}
        assert settle(store, view, read, **clicked, by="u2") == [APP]
        if between == "another choice":
            later = room_view(store)
            assert project_decision(store, later, store.decide("applications", "pbbm_bridging_vbe", by="u3",
                                                               reason="the bridging")) == [APP]
        elif between == "another Start value":
            save_brief(ws, edit_field(_head(ws), APP, value=["APP-05"], status=EDITED, by="u3"), actor="u3", reason="Start")
            assert [p.state for p in pending(_head(ws), view)] == ["two_values"]
        version, rows = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version, store.decisions()
        if between == "nothing":
            assert settle(store, view, read, **clicked, by="u1") == []
        else:
            with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
                settle(store, view, read, **clicked, by="u1")
        nothing_written(ws, store, version, rows)

    # [Apply] twice while another two-value item of the decision stays open (CR-1, a known gap: the click names no fields,
    # so that item cannot be told from a field changed after the [Apply] was shown; this was 200 before the follow-up)
    spec = {"arms": ARMS}
    brief = edit_field(_scenarios((["EX-01"], REF, "room"), (["EX-01"], TEST, "room")), F1, value="fed", status=EDITED,
                       by="u1")                                             # the room's draft on A's; Start's fed on B's
    ws, store = _project(tmp_path / "apply-beside-two-values", brief)
    store.decide("food:EX-01", "fasted", by="u2", reason="the protocol")       # alone: not projected
    read, view, items = _shown(ws, store, spec)
    assert sorted((p.path, p.state) for p in pending(_head(ws), view)) == [(F0, "write"), (F1, "two_values")]
    item = items["brief:food:EX-01"]                                           # [Apply]'s, and the two-value item beside it
    assert f"brief:food:EX-01:{F1}" in items and (item.takes, _asks(item, "apply")) == (("apply",), "fasted")
    clicked = {"decision": "food:EX-01", "take": "apply", "path": "", "seen": item.seen, "value": _asks(item, "apply")}
    assert settle(store, view, read, **clicked, by="u2") == [F0]               # u2's [Apply] writes A's food only
    version, rows = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version, store.decisions()
    assert [(p.path, p.state) for p in pending(_head(ws), view)] == [(F1, "two_values")]
    with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
        settle(store, view, read, **clicked, by="u1")
    nothing_written(ws, store, version, rows)                                  # no version, no row from u1

    # a closed two-value item whose field shows the value asked for while the decision's write there is open: A1's
    # EXTRACTED APP-12, which [Apply] would confirm, is not the room's choice settled
    ws, store = _with_two_values(tmp_path / "extracted")
    read, view, item = _shown_once(ws, store)
    cleared = edit_field(_head(ws), APP, status=FieldStatus.MISSING, by="u1")
    save_brief(ws, agent_set(cleared, APP, value=["APP-12 food effect"], unit=None, citations=(_SAID,),
                             status=FieldStatus.EXTRACTED, confidence=None, by="agent:A1"),
               actor="agent:A1", reason="recorded from the proposal")
    head = _head(ws)
    (left,) = need_items(pending(head, view), head, view)              # [Apply] would confirm it; the two values are gone
    assert (left.id, head.get(APP).value, head.get(APP).status) == ("brief:applications", ["APP-12 food effect"],
                                                                   FieldStatus.EXTRACTED)
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
        settle(store, view, read, decision="applications", take="room", path=APP, seen=item.seen,
               value=_asks(item, "room"), by="u1")
    nothing_written(ws, store, version, read)

    # [Keep Start's] on an item that closed while the field still shows Start's value, but no choice of the room's in force
    # agrees with it there: nothing was settled to it. A third person set A's scenario intravenous on Start (the food
    # decision no longer places it), or the card stopped offering the room's applications choice
    spec = {"arms": ARMS}
    brief = edit_field(_scenarios((["EX-01"], REF, "room"), (["EX-01"], TEST, "room")), F0, value="fed", status=EDITED,
                       by="u1")                                             # Start's fed on A's scenario
    ws, store = _project(tmp_path / "start-intravenous", brief)
    assert _decide(monkeypatch, store, spec, "food:EX-01", "fasted") == [F1]   # u2's fasted: A's holds two values
    read, view, items = _shown(ws, store, spec)
    item = items[f"brief:food:EX-01:{F0}"]
    assert (item.takes, _asks(item, "start")) == (("room", "start"), "fed")
    save_brief(ws, edit_field(_head(ws), "scenarios[0].route", value="iv_infusion", status=EDITED, by="u3"), actor="u3",
               reason="Start")
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    assert pending(_head(ws), view) == () and _head(ws).get(F0).value == "fed"
    with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
        settle(store, view, read, decision="food:EX-01", take="start", path=F0, seen=item.seen,
               value=_asks(item, "start"), by="u1")
    nothing_written(ws, store, version, read)                         # the room's choice stays u2's fasted

    ws, store = _with_two_values(tmp_path / "start-out-of-force")
    read, _view_then, item = _shown_once(ws, store)
    store.set_question(QUESTION, by="u3", confirmed=True, reason="the card no longer names the food effect")
    later = room_view(store)                                          # the route's read at the click
    assert picks(later, store.decisions(), only={"applications"}) == () and pending(_head(ws), later) == ()
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
        settle(store, later, store.decisions(), decision="applications", take="start", path=APP, seen=item.seen,
               value=_asks(item, "start"), by="u1")
    nothing_written(ws, store, version, read)

    # Start's "not applicable" as the value asked for: u2's [Keep Start's], then u1's [Keep Start's] is done and u1's [Use
    # the room's] refused (each on a fresh project), neither writing anything
    for second in ("start", "room"):
        ws = _synthetic(tmp_path / f"not-applicable-{second}")
        store = DataRoomStore(ws)
        save_brief(ws, edit_field(empty_brief("Exampleamide", by="u1"), APP, status=FieldStatus.NOT_APPLICABLE, by="u1"),
                   actor="u1", reason="Start")
        store.decide("applications", "food_effect", by="u2", reason="the food effect")      # alone: not projected
        read, view, item = _shown_once(ws, store)
        assert [(v.side, v.value) for v in item.values] == [("start", "not applicable"), ("room", "APP-12 food effect")]
        clicked = {"decision": "applications", "path": APP, "seen": item.seen}
        assert settle(store, view, read, **clicked, take="start", value=_asks(item, "start"), by="u2") == []
        version, rows = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version, store.decisions()
        assert rows["applications"]["chosen"] == "as-on-start:APP-01"
        if second == "start":
            assert settle(store, view, read, **clicked, take="start", value=_asks(item, "start"), by="u1") == []
        else:
            with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
                settle(store, view, read, **clicked, take="room", value=_asks(item, "room"), by="u1")
        nothing_written(ws, store, version, rows)

    # no brief (`seed` writes none): nothing can have been shown, so nothing was settled to the value asked for
    ws = _synthetic(tmp_path / "no-brief")
    store = DataRoomStore(ws)
    read, view = store.decisions(), room_view(store)
    (pick,) = picks(view, read, only={"applications"})
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID) is None
    with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
        settle(store, view, read, decision="applications", take="apply", path="", seen="0" * 64, value=", ".join(pick.value),
               by="u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID) is None and store.decisions() == read


@pytest.mark.req("T-41")
def test_a_crash_between_codes_version_and_the_persons_leaves_the_two_value_item(tmp_path, monkeypatch):
    # CR-5: [Use the room's] on a `set_studies` two-value placement (test_each_brief_version_has_one_writer's case (e)); a
    # crash after code's version leaves it the head: the item is still the two values, shown anew, not [Apply]
    spec = {"arms": [("EX-01", "A", REF, 100.0)]}
    typed = EMPTY
    for sub, value in (("route", "oral"), ("dose", 100), ("product", REF), ("food_state", "fed")):
        typed = edit_field(typed, f"scenarios[0].{sub}", value=value, status=EDITED, by="u1")
    ws, store = _project(tmp_path, typed)
    store.decide("food:EX-01", "fasted", by="u2", reason="the protocol")              # alone: not projected
    read, view, items = _shown(ws, store, spec)
    item_id = f"brief:food:EX-01:{F0}"
    before = items[item_id]
    assert before.kind == "two_values" and before.takes == ("room", "start")
    saves, real = [], save_brief

    def crash_on_the_second(*args, **kwargs):
        saves.append(kwargs["actor"])
        if len(saves) == 2:
            raise RuntimeError("the process died")
        return real(*args, **kwargs)
    monkeypatch.setattr("modeler_project.room_decisions.save_brief", crash_on_the_second)
    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version
    with pytest.raises(RuntimeError, match="the process died"):
        settle(store, view, read, decision="food:EX-01", take="room", path=F0, seen=before.seen,
               value=_asks(before, "room"), by="u1")
    monkeypatch.setattr("modeler_project.room_decisions.save_brief", real)
    assert saves == [CODE, "u1"]
    latest = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert (latest.version, latest.created_by) == (version + 1, CODE)                 # the head is code's version
    head = _head(ws)
    assert head.get("scenarios[0].studies").value == ["EX-01"] and head.get(F0) == typed.get(F0)    # studies set; Start's fed
    read, view, items = _shown(ws, store, spec)
    after = items[item_id]
    assert [(p.path, p.state) for p in pending(head, view)] == [(F0, "two_values")]
    assert (after.kind, after.id) == ("two_values", item_id) and "brief:food:EX-01" not in items
    assert after.seen != before.seen                                                  # shown anew
    with pytest.raises(SettleRefused, match="changed since it was shown: look again"):
        settle(store, view, read, decision="food:EX-01", take="room", path=F0, seen=before.seen,
               value=_asks(before, "room"), by="u1")
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == version + 1
    assert settle(store, view, read, decision="food:EX-01", take="room", path=F0, seen=after.seen,
                  value=_asks(after, "room"), by="u1") == [F0]
    assert _writers(ws, version + 1) == [("u1", {"u1"})]                              # the food in one version, the clicker's
    assert _head(ws).get(F0).value == "fasted" and _shown(ws, store, spec)[2] == {}
