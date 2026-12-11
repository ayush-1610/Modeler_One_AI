"""Plan 2026-11-24 §7, phase 4: what the Data room already said is not typed again at Start or on Review & sign.

A live room on the synthetic delivery (the made-up Exampleamide, `dataroom.synthetic`; never client data), its agents'
answers written straight into the store as A6-A8 would submit them, every decision taken as suggested. Read through the
one reader (`room_basis`), it drafts the brief (B4), advises Start where a person's word differs (B5), reaches the model
plan's food-effect rule and warns where the plan departs from it (R2, B7), names its decisions, open requests, NCA
findings and BLQ convention among the MAP's limitations (B6), and offers the VBE panel its formulations and observed BE
summary (B8).
"""

from __future__ import annotations

import pytest

from modeler_intake.room_specs import Fact, ProductRef, QuestionCard
from modeler_project import brief_from_room
from modeler_project.artifacts import ArtifactKind
from modeler_project.brief import APPLICATIONS, FieldStatus, ProjectBrief, empty_brief
from modeler_project.brief_from_room import (
    CODE,
    RoomError,
    agencies,
    draft_brief_from_room,
    draft_from_room,
    match,
    route_of,
    wanted_scenarios,
)
from modeler_project.brief_ops import BRIEF_ID, agent_set, edit_field, save_brief
from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.dataroom.checklist import APPLICATIONS as ROOM_APPLICATIONS
from modeler_project.dataroom.checklist import NONE
from modeler_project.dataroom.model import NcaReproduction, NcaSettings
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import QUESTION, delivery_zip, seed
from modeler_project.plan import (
    Structure,
    blocking,
    build_default,
    effective_applications,
    map_from_plan,
    map_limitations,
    room_limitations,
    structure_from_brief,
    validate,
)
from modeler_project.review import applications as review_applications
from modeler_project.review import vbe_suggestion
from modeler_project.risk_draft import RULE
from modeler_project.room_basis import (
    ROOM_TO_BRIEF,
    ArmLine,
    DecisionLine,
    RequestLine,
    RoomBasis,
    RoomCite,
    StatedLine,
    basis_from_view,
    room_basis,
)
from modeler_project.steps import room_advice, start_problems
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace
from pbpk_domain.campaign.split import StudyClass

from .test_room_decisions import _changes, _writers

pytestmark = pytest.mark.req("T-41", "T-47")


def _room(tmp_path, *, confirmed: bool = True, decide: bool = True) -> Workspace:
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    store = DataRoomStore(ws)
    store.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(store, use_ocr=False, workers=1)
    seed(store, confirmed=confirmed)
    if decide:
        for d in room_view(store).decisions:
            store.decide(d.id, d.suggested, by="Dr Modeller", reason="as suggested")
    return ws


@pytest.fixture
def ws(tmp_path) -> Workspace:
    return _room(tmp_path)


def _person(brief: ProjectBrief, path: str, value) -> ProjectBrief:
    return edit_field(brief, path, value=value, status=FieldStatus.EDITED, by="u1")


# --- the mapping table and the reader --------------------------------------------------------------------------------


def test_every_room_application_maps_to_brief_codes_that_exist_with_the_meaning_checked():
    codes = {label.split(" ", 1)[0]: label for label in APPLICATIONS}
    assert set(ROOM_TO_BRIEF) == {a.id for a in ROOM_APPLICATIONS} | {NONE}
    assert all(code in codes for mapped in ROOM_TO_BRIEF.values() for code in mapped)
    named = {room: [codes[c] for c in mapped] for room, mapped in ROOM_TO_BRIEF.items()}
    assert named["pbbm_bridging_vbe"] == ["APP-11 absorption and formulation", "APP-14 virtual bioequivalence"]
    assert named["food_effect"] == ["APP-12 food effect"] and named["acid_reducing_agents"] == ["APP-13 pH-dependent DDI"]
    assert named["ddi_victim"] == named["ddi_perpetrator"] == ["APP-03 enzyme DDI"]
    assert named["transporter_ddi"] == ["APP-04 transporter DDI"] and named["pediatric"] == ["APP-06 pediatric extrapolation"]
    assert named["organ_impairment.renal_impairment"] == ["APP-08 renal impairment"]
    assert named["organ_impairment.hepatic_impairment"] == ["APP-07 hepatic impairment"]
    assert named["fih_dose_prediction"] == ["APP-02 FIH translation"]
    assert named["special_populations.pregnancy"] == ["APP-09 pregnancy and lactation"]
    assert named["special_populations.geriatrics"] == named["special_populations.ethnicity"] == [
        "APP-10 geriatrics, obesity, ethnicity"]
    assert named[NONE] == ["APP-01 model build and verification"]


def test_the_reader_gives_what_the_send_rests_on(ws):
    basis = room_basis(ws)
    assert basis.source == "live" and basis.confirmed and basis.full
    assert basis.applications == ("pbbm_bridging_vbe",) and basis.codes == ("APP-11", "APP-14") and basis.applications_chosen
    assert [(p.name, p.role, p.formulation, p.sent) for p in basis.products] == [
        ("Refamide 100 mg", "reference", "Refamide_100_mg", True), ("Exampleamide 100 mg", "test", "Exampleamide_100_mg", True),
        ("Exampleamide 100 mg reformulated", "reformulated", "Exampleamide_100_mg_reformulated", True)]
    a, b = basis.arms
    assert (a.study_id, a.product, a.plan_role, b.study_id, b.plan_role) == (
        "EX-01-A", "Refamide 100 mg", "calibration", "EX-01-B", "verification")
    assert (a.route.text, a.dose.value, a.dose.unit, a.food.value, a.population_db) == ("oral", 100.0, "mg", "fasted",
                                                                                       "Asian_Tanaka_1996")
    assert a.dose.cites[0].quote == "Each subject received 100 mg" and a.dose.cites[0].citation().page == 1
    assert all(not d.waiting and d.reason == "as suggested" for d in basis.decisions)
    assert {r.id for r in basis.open_requests if not r.required} == {"C-05"}             # a draft's "usually needed"
    assert basis.blq == (("EX-01: the observed arithmetic mean profiles sent to the model count a concentration below "
                          "the LLOQ (0.5 ng/mL) as 0 (3 such values in the proposed modeling set); the geometric means "
                          "leave them out"),)
    # the card and its applications only, with no assembly of the room: what Start and the Inputs check read
    light = room_basis(ws, full=False)
    assert not light.full and light.codes == basis.codes and light.arms == () and room_limitations(light) == ()


def test_no_room_or_no_card_reads_as_none(tmp_path):
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    assert room_basis(ws) is None and room_basis(ws, full=False) is None


# --- B4: the brief drafted from the room -------------------------------------------------------------------------------


def test_start_is_drafted_from_the_rooms_card_and_studies_each_a_draft_with_its_quotes(ws):
    brief, drafted, kept = draft_from_room(empty_brief("Exampleamide", by="u1"), room_basis(ws))
    assert kept == []
    record = brief.get("qoi.text")
    assert (record.status, record.by, record.value) == (FieldStatus.DRAFTED, CODE, QUESTION.question)
    assert brief.value("qoi.text") is None                     # a draft is not a value until a person confirms it
    assert brief.get("qoi.context_of_use").value == QUESTION.context_of_use
    assert brief.get("qoi.applications").value == ["APP-11 absorption and formulation", "APP-14 virtual bioequivalence"]
    assert "chosen in the Data room" in brief.get("qoi.applications").note
    assert brief.get("proj.agencies").value == ["Health Canada"]
    assert [(brief.get(f"products[{i}].name").value, brief.get(f"products[{i}].role").value) for i in range(3)] == [
        ("Refamide 100 mg", "REFERENCE"), ("Exampleamide 100 mg", "TEST"), ("Exampleamide 100 mg reformulated", "TEST")]
    scenarios = [{f: brief.get(f"scenarios[{i}].{f}").value for f in ("route", "dose", "food_state", "product")}
                 for i in range(len(brief.groups["scenarios"]))]
    assert scenarios == [{"route": "oral", "dose": 100.0, "food_state": "fasted", "product": "Refamide 100 mg"},
                         {"route": "oral", "dose": 100.0, "food_state": "fasted", "product": "Exampleamide 100 mg"}]
    dose = brief.get("scenarios[0].dose")
    assert dose.citations[0].quote == "Each subject received 100 mg" and dose.citations[0].source.startswith("Data room: ")
    assert brief.get("scope.formulation_types").value == ["ir_tablet"]
    assert (brief.get("populations[0].kind").value, brief.get("populations[0].ethnicity").value) == ("healthy",
                                                                                                  "Asian_Tanaka_1996")
    # then the ICH M15 ratings by the rule, as Start drafts them
    assert {"m15.influence_suggested", "m15.consequence_suggested", "m15.influence", "m15.consequence"} <= set(drafted)
    assert all(brief.get(p).status is FieldStatus.DRAFTED for p in drafted)
    # the human-only fields are never touched
    assert brief.get("acceptance.tier").status is FieldStatus.MISSING
    assert brief.get("m15.influence_rating").status is FieldStatus.MISSING


def test_a_card_quote_becomes_the_drafts_citation():
    card = QUESTION.model_copy(update={"regulator": "US FDA and EMA", "quotes": [
        Fact(field="question.text", value="perform like", quote="perform like the reference product in vivo",
             file="Exampleamide delivery/Cover letter.txt", part="body")]})
    basis = RoomBasis(card=card, confirmed=True, applications=("food_effect",),
                      card_cites={"question.text": (RoomCite(file="Exampleamide delivery/Cover letter.txt", sha256="a" * 64,
                                                             part="body", quote="perform like the reference"),)})
    brief, _drafted, _kept = draft_from_room(empty_brief("Exampleamide", by="u1"), basis)
    (cite,) = brief.get("qoi.text").citations
    assert (cite.doc_sha256, cite.page, cite.quote, cite.source) == ("a" * 64, 1, "perform like the reference",
                                                                      "Data room: Cover letter.txt")
    assert brief.get("qoi.applications").value == ["APP-12 food effect"]
    assert brief.get("proj.agencies").value == ["FDA", "EMA"]
    assert "as read from the question card" in brief.get("qoi.applications").note


def test_words_the_brief_reads_by_name_and_nothing_else():
    assert agencies("Health Canada") == ["Health Canada"] and agencies("US FDA, then EMA") == ["FDA", "EMA"]
    assert agencies("the Swiss agency") == []                           # never guessed: left for a person
    assert [route_of(t) for t in ("oral", "intravenous infusion over 1 h", "IV bolus", "subcutaneous")] == [
        "oral", "iv_infusion", "iv_bolus", None]


def test_a_persons_value_and_a_documents_are_never_overwritten_and_start_advises(ws):
    basis = room_basis(ws)
    brief = _person(empty_brief("Exampleamide", by="u1"), "qoi.text", "Predict exposure of the 50 mg tablet")
    brief = _person(brief, "qoi.applications", ["APP-01"])
    brief = agent_set(brief, "proj.agencies", value=["FDA"], unit=None, citations=(), status=FieldStatus.EXTRACTED,
                      confidence="A", by="agent:A1")
    brief = edit_field(brief, "qoi.context_of_use", status=FieldStatus.NOT_APPLICABLE, by="u1")
    drafted_brief, drafted, kept = draft_from_room(brief, basis)
    for path in ("qoi.text", "qoi.applications", "proj.agencies", "qoi.context_of_use"):
        assert drafted_brief.get(path) == brief.get(path) and path not in drafted
    assert kept == ["qoi.text", "qoi.applications", "proj.agencies"]   # "not applicable" holds no value to differ from
    advice = {a.path: a.message for a in room_advice(drafted_brief, basis)}
    assert set(advice) == {"qoi.text", "qoi.applications"}
    assert advice["qoi.text"].startswith("Question of interest: the Data room's confirmed question card asks “Does the "
                                         "reformulated Exampleamide tablet")
    assert "APP-11, APP-14" in advice["qoi.applications"] and "Start says APP-01" in advice["qoi.applications"]
    # advice, never a block: Start's own list does not carry it
    assert not any("Data room" in p for p in start_problems(drafted_brief))
    # an unconfirmed card advises nothing, and drafts nothing
    unconfirmed = basis.model_copy(update={"confirmed": False})
    assert room_advice(drafted_brief, unconfirmed) == []
    with pytest.raises(RoomError, match="not confirmed"):
        draft_from_room(brief, unconfirmed)


def test_an_earlier_draft_gives_way_to_the_room_and_a_scenario_is_completed_not_duplicated(ws):
    brief = empty_brief("Exampleamide", by="u1")
    brief = agent_set(brief, "qoi.text", value="Objective: predict exposure.", unit=None, citations=(),
                      status=FieldStatus.DRAFTED, confidence=None, by="code:start-reading")
    for field, value in (("route", "oral"), ("dose", 100.0)):              # code read one strength from the proposal
        brief = agent_set(brief, f"scenarios[0].{field}", value=value, unit=None, citations=(), status=FieldStatus.DRAFTED,
                          confidence=None, by="code:start-reading")
    brief = _person(brief, "scenarios[1].route", "oral")                     # a person's fed scenario
    brief = _person(brief, "scenarios[1].food_state", "fed")
    drafted_brief, drafted, _kept = draft_from_room(brief, room_basis(ws))
    assert drafted_brief.get("qoi.text").value == QUESTION.question and drafted_brief.get("qoi.text").by == CODE
    assert "scenarios[0].food_state" in drafted and not [p for p in drafted if p.startswith("scenarios[1].")]
    items = drafted_brief.groups["scenarios"]
    assert len(items) == 3
    assert (drafted_brief.get("scenarios[0].food_state").value, drafted_brief.get("scenarios[0].product").value) == (
        "fasted", "Refamide 100 mg")                                         # completed, its drafts kept
    assert drafted_brief.get("scenarios[1]" + ".food_state") == brief.get("scenarios[1].food_state")   # the person's, untouched
    assert drafted_brief.get("scenarios[2].product").value == "Exampleamide 100 mg"
    # drafting again changes nothing: no new draft, no new version
    again, more, _ = draft_from_room(drafted_brief, room_basis(ws))
    assert [p for p in more if not p.startswith("m15.")] == [] and again.groups["scenarios"] == items


def test_the_brief_is_saved_by_its_writers_and_the_data_plan_follows(ws):
    # the owner's point 1 on PR #216 (2026-12-04): the room's drafts in a version by code:data-room, then the rule's
    # ratings in one by code:m15-draft-rule, each naming who asked; no longer one version in the asker's name
    save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="project started")
    first = draft_brief_from_room(ws, by="u1")
    assert "qoi.text" in first["drafted"] and first["kept"] == [] and first["advice"] == []
    room, rule = ws.versions(ArtifactKind.BRIEF, BRIEF_ID)[1:]
    assert (room.version, room.created_by, rule.version, rule.created_by) == (2, CODE, 3, RULE)
    assert room.reason.startswith("drafted from the Data room, asked by u1: ")
    assert ws.latest(ArtifactKind.REQUIREMENTS, "main") is not None
    second = draft_brief_from_room(ws, by="u1")
    assert second["drafted"] == [] and ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == 3


ROOM_DRAFTED = "drafted from the Data room, asked by {}: "
RULE_DRAFTED = "the ICH M15 ratings drafted by the rule from the brief's question and context of use, asked by {}: "


def test_the_drafters_versions_have_code_as_their_writer(ws):
    # the owner's point 1 on PR #216 (2026-12-04): "Fill from Data room" saves code's records in a version by
    # code:data-room, with a reason naming who asked; the rule's ICH M15 ratings in a version of their own by
    # code:m15-draft-rule (each version has one writer, the owner on PR #215); the data plan follows once, in the asker's name
    save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="project started")
    first = draft_brief_from_room(ws, by="u1")
    assert _writers(ws, 1) == [(CODE, {CODE}), (RULE, {RULE})]
    (room, drafted), (rule, ruled) = _changes(ws, 1)
    assert room.reason.startswith(ROOM_DRAFTED.format("u1")) and rule.reason.startswith(RULE_DRAFTED.format("u1"))
    named = room.reason.removeprefix(ROOM_DRAFTED.format("u1")).split(", ")
    rated = rule.reason.removeprefix(RULE_DRAFTED.format("u1")).split(", ")
    assert set(named) == set(drafted) and "qoi.text" in named and not any(p.startswith("m15.") for p in named)
    assert set(rated) == set(ruled) and {"m15.influence_suggested", "m15.consequence_suggested"} <= set(rated)
    assert first["drafted"] == named + rated                    # both, as before: the room's paths, then the rule's
    plans = ws.versions(ArtifactKind.REQUIREMENTS, "main")
    assert [(p.created_by, p.derived_from) for p in plans] == [("u1", (rule.ref,))]     # derived once, from the rule's
    # drafting again: nothing drafted, no version
    assert draft_brief_from_room(ws, by="u1")["drafted"] == []
    assert ws.latest(ArtifactKind.BRIEF, BRIEF_ID).version == 3 and len(ws.versions(ArtifactKind.REQUIREMENTS, "main")) == 1


def test_a_fill_that_drafts_only_ratings_makes_only_the_rules_version(ws, monkeypatch):
    # each writer's version only when that writer drafted something: here the rule alone, naming who asked
    save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="project started")
    with monkeypatch.context() as m:                            # the room's drafts in the brief, the ratings left empty
        m.setattr(brief_from_room, "draft_risk", lambda brief, **_kw: (brief, []))
        draft_brief_from_room(ws, by="u1")
    head = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    version = head.version
    assert ProjectBrief.from_content(head.content).get("m15.influence_suggested").status is FieldStatus.MISSING
    filled = draft_brief_from_room(ws, by="u2")
    assert _writers(ws, version) == [(RULE, {RULE})]
    ((rule, ruled),) = _changes(ws, version)
    assert rule.reason == RULE_DRAFTED.format("u2") + ", ".join(filled["drafted"])
    assert filled["drafted"] and all(p.startswith("m15.") for p in filled["drafted"]) and set(ruled) == set(filled["drafted"])
    assert ws.versions(ArtifactKind.REQUIREMENTS, "main")[-1].derived_from == (rule.ref,)   # the data plan follows the rule's


def test_a_crash_between_the_drafters_versions_is_mended_by_the_next_fill(ws, monkeypatch):
    # the room's version saved, the rule's not: the head holds the room's drafts and no rating, and no data plan follows
    save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="project started")
    calls = []

    def second_fails(*args, **kwargs):
        calls.append(kwargs["actor"])
        if len(calls) == 2:                                     # the rule's version: after the room's, before the plan
            raise OSError("the disk went away")
        return save_brief(*args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(brief_from_room, "save_brief", second_fails)
        with pytest.raises(OSError, match="the disk went away"):
            draft_brief_from_room(ws, by="u1")
    assert calls == [CODE, RULE] and ws.latest(ArtifactKind.REQUIREMENTS, "main") is None
    head = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert (head.version, head.created_by) == (2, CODE) and head.reason.startswith(ROOM_DRAFTED.format("u1"))
    brief = ProjectBrief.from_content(head.content)
    assert brief.get("qoi.text").by == CODE
    assert all(brief.get(p).status is FieldStatus.MISSING for p in ("m15.influence_suggested", "m15.consequence_suggested",
                                                                     "m15.influence", "m15.consequence"))
    # the next fill drafts the ratings alone, in the rule's version, and no room path again
    mended = draft_brief_from_room(ws, by="u1")
    assert mended["drafted"] and all(p.startswith("m15.") for p in mended["drafted"])
    assert _writers(ws, 2) == [(RULE, {RULE})]
    rule = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert rule.reason == RULE_DRAFTED.format("u1") + ", ".join(mended["drafted"])
    assert [(p.created_by, p.derived_from) for p in ws.versions(ArtifactKind.REQUIREMENTS, "main")] == [("u1", (rule.ref,))]


def test_no_confirmed_card_no_draft(tmp_path):
    ws = _room(tmp_path, confirmed=False, decide=False)
    save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="project started")
    with pytest.raises(RoomError, match="not confirmed"):
        draft_brief_from_room(ws, by="u1")
    bare = Workspace(FileProjectStore(tmp_path / "other"), "t1", "p2")
    with pytest.raises(RoomError, match="no question card"):
        draft_brief_from_room(bare, by="u1")


# --- P6: each scenario's studies, and the match on study, route, dose and product (round 9) -----------------------------

DRAFTED, EDITED, EXTRACTED = FieldStatus.DRAFTED, FieldStatus.EDITED, FieldStatus.EXTRACTED


def _room_cite(quote: str) -> RoomCite:
    return RoomCite(file="Delivery/Clinical/synopsis.pdf", sha256="a" * 64, part="p1", quote=quote)


def _arm(study: str, treatment: str, food: str | None, *, cite: str = "", product: str = "P", dose: float = 100.0,
         route: str = "oral") -> ArmLine:
    """An arm as `room_basis.arms_of` reads it: its food row "fed", "fasted" or none, quoting `cite` when given."""
    return ArmLine(study=study, treatment=treatment, study_id=f"{study}-{treatment}", product=product,
                   route=StatedLine(text=route), dose=StatedLine(text=f"{dose:g} mg", value=dose, unit="mg"),
                   food=StatedLine(text=food, value=food, cites=(_room_cite(cite),) if cite else ()) if food else None)


def _food_decided(*sids: str) -> tuple[DecisionLine, ...]:
    """A person's `food:<sid>` decision on each study (the drafter reads the ids only; each arm's food row holds the pick)."""
    return tuple(DecisionLine(id=f"food:{sid}", title=f"Fed or fasted: {sid}", chosen="Fasted", suggested=True,
                              waiting=False, by="u1") for sid in sids)


def _basis(arms, decisions=()) -> RoomBasis:
    return RoomBasis(card=QUESTION, confirmed=True, arms=tuple(arms), decisions=tuple(decisions))


def _brief_with(scenarios: list[dict]) -> ProjectBrief:
    """Scenario i holds the fields of `scenarios[i]`: a bare value (DRAFTED by code:start-reading), or a tuple
    `(value, status, by[, decision[, quotes]])`, through `agent_set` for DRAFTED and EXTRACTED and `edit_field` otherwise;
    `studies` through `agent_set` as `CODE`, its one writer."""
    brief = empty_brief("X", by="u1")
    for i, fields in enumerate(scenarios):
        for sub, given in fields.items():
            spec = given if isinstance(given, tuple) else (given, DRAFTED, CODE if sub == "studies" else "code:start-reading")
            value, status, by, decision, quotes = spec + (None, ())[len(spec) - 3:]
            path, cites = f"scenarios[{i}].{sub}", tuple(_room_cite(q).citation() for q in quotes)
            if status in (DRAFTED, EXTRACTED):
                brief = agent_set(brief, path, value=value, unit=None, citations=cites, status=status, confidence=None, by=by)
            else:
                brief = edit_field(brief, path, value=value, status=status, by=by, citations=cites, decision=decision)
    return brief


def test_each_drafted_scenario_carries_its_study_ids_and_a_decided_study_is_never_merged():
    a, c = _arm("A", "T", "fasted", cite="A fasted"), _arm("C", "T", "fasted", cite="C fasted")
    brief, _d, _k = draft_from_room(empty_brief("X", by="u1"), _basis([a, c]))
    assert brief.get("scenarios[0].studies").value == ["A", "C"] and len(brief.groups["scenarios"]) == 1
    assert brief.get("scenarios[0].food_state").citations[0].quote == "A fasted"       # the first arm's, as today
    b = _arm("B", "T", "fasted", cite="meal")
    brief, _d, _k = draft_from_room(empty_brief("X", by="u1"), _basis([a, b], _food_decided("B")))
    assert [brief.get(f"scenarios[{i}].studies").value for i in range(2)] == [["A"], ["B"]]
    assert brief.get("scenarios[1].studies").by == CODE and brief.get("scenarios[1].studies").status is FieldStatus.DRAFTED


# Each row: (case, the brief's scenarios as `_brief_with` takes them, the arms, `decided`, the scenario each wanted item
# takes). Every scenario is oral/100/P unless the row says otherwise; an arm cites nothing unless its row names a quote,
# so `decided` maps each decided study to `()`.
OP = {"route": "oral", "dose": 100.0, "product": "P"}
_FOOD_EDITED = [{**OP, "food_state": ("fasted", EDITED, "u1")}, {**OP, "food_state": ("fed", EDITED, "u1")}]
MATCH_CASES = [
    ("pass 2", [{**OP}], [_arm("A", "T", "fasted")], {}, [0]),
    # A takes S0 in pass 2, and A also fits S1
    ("pass 4 yields to a stated arm that fits", [{**OP}, {**OP}], [_arm("A", "T", "fasted"), _arm("B", "T", "fed")],
     {"B": ()}, [0, None]),
    ("pass 4, chosen food first", _FOOD_EDITED, [_arm("B", "T", "fed")], {"B": ()}, [1]),
    ("the same, fasted", _FOOD_EDITED, [_arm("B", "T", "fasted")], {"B": ()}, [0]),
    ("pass 4, empty before another value", [{**OP, "food_state": ("fed", EDITED, "u1")}, {**OP}], [_arm("B", "T", "fasted")],
     {"B": ()}, [1]),
    ("pass 1", [{**OP, "studies": ["B"], "food_state": ("fed", DRAFTED, CODE)}], [_arm("B", "T", "fasted")], {"B": ()}, [0]),
    ("pass 3, a person's dose", [{**OP, "studies": ["B"], "dose": (50.0, EDITED, "u1")}], [_arm("B", "T", "fasted")],
     {"B": ()}, [0]),
    # T2 takes S0 in pass 1; T2 also fits S1, so T1 is added
    ("pass 3 skips what another arm of the study fits", [{**OP, "studies": ["B"], "dose": (50.0, EDITED, "u1")}] * 2,
     [_arm("B", "T1", "fasted"), _arm("B", "T2", "fasted", dose=50.0)], {"B": ()}, [None, 0]),
    ("pass 3, product that agrees first",
     [{**OP, "studies": ["B"], "product": "Q", "dose": 50.0}, {**OP, "studies": ["B"], "product": "P", "dose": 50.0}],
     [_arm("B", "T", None, product="P", dose=100.0)], {"B": ()}, [1]),
    ("another study's room draft", [{**OP, "food_state": ("fasted", DRAFTED, CODE, None, ("A fasted",))}],
     [_arm("B", "T", "fasted")], {"B": ()}, [None]),
    ("another decision's id", [{**OP, "food_state": ("fed", EDITED, "u1", "food:C")}], [_arm("B", "T", "fed")],
     {"B": (), "C": ()}, [None]),
    ("studies read less the decided", [{**OP, "studies": ["A", "C"], "food_state": ("fasted", DRAFTED, CODE)}],
     [_arm("A", "T", "fasted"), _arm("C", "T", "fed")], {"C": ()}, [0, None]),
    ("all became decided: no studies",
     [{**OP, "studies": ["A", "C"], "food_state": ("fasted", DRAFTED, CODE, None, ("A fasted",))}],
     [_arm("A", "T", "fasted"), _arm("C", "T", "fed")], {"A": (), "C": ()}, [None, None]),
]


@pytest.mark.parametrize("case, scenarios, arms, decided, expected", MATCH_CASES)
def test_match_takes_a_scenario_by_study_then_route_dose_and_product_ordered_by_food(case, scenarios, arms, decided, expected):
    brief = _brief_with(scenarios)
    assert match(brief, wanted_scenarios(arms, decided=decided), decided=decided) == expected, case


def test_the_drafter_skips_a_field_its_decision_set_and_drops_a_study_that_became_decided():
    a, c = _arm("A", "T", "fasted", cite="A fasted"), _arm("C", "T", "fed", cite="meal")
    brief = _brief_with([{"studies": (["A", "C"], DRAFTED, CODE), "food_state": ("fasted", DRAFTED, CODE)}])
    drafted, paths, kept = draft_from_room(brief, _basis([a, c], _food_decided("C")))
    assert drafted.get("scenarios[0].studies").value == ["A"] and drafted.get("scenarios[1].studies").value == ["C"]
    assert drafted.get("scenarios[1].food_state").value == "fed"
    mine = edit_field(drafted, "scenarios[1].food_state", value="fasted", status=FieldStatus.EDITED, by="u2",
                      citations=(), decision="food:C")
    again, paths, kept = draft_from_room(mine, _basis([a, c], _food_decided("C")))
    assert again.get("scenarios[1].food_state") == mine.get("scenarios[1].food_state")
    assert "scenarios[1].food_state" not in paths and "scenarios[1].food_state" not in kept


# --- R2 and B7: the model plan ---------------------------------------------------------------------------------------


def _food_room(**more) -> RoomBasis:
    card = QuestionCard(question="What is the food effect on Exampleamide exposure?",
                        products=[ProductRef(name="Exampleamide 100 mg", role="test")])
    return RoomBasis(card=card, confirmed=True, applications=("food_effect",), **more)


def _row(sid, route="oral", dose=10.0, food="fasted"):
    return {"study_id": sid, "n": 12, "route": route, "dose_mg": dose, "formulation": "solution", "food_state": food,
            "n_timepoints": 6, "origin": "LITERATURE", "evaluable": True, "design": "SD",
            **({"infusion_time_min": 60} if route == "iv_infusion" else {}),
            "profile": {"times": [0.5, 1, 2, 4, 8, 12], "values": [5, 9, 7, 4, 1, 0.3], "time_unit": "h", "unit": "µmol/l"}}


ROWS = [_row("iv-1", "iv_infusion", 250), _row("po-10"), _row("po-50", dose=50), _row("fed-50", food="fed", dose=50),
        _row("fed-100", food="fed", dose=100)]


def _cpf():
    from modeler_project.inputs import calculated_permeability
    from pbpk_domain.cpf.models import CPF, ParameterRecord, ParameterStatus, Provenance

    prov = Provenance(source_type="Publication", reference="review")
    # with an elimination pathway and PK-Sim's calculated permeability (T1a): the MAP check refuses an oral project
    # without either (T11)
    return CPF(compound="Exampleamide", parameters=(*(
        ParameterRecord(id=pid, value=v, unit=u, status=ParameterStatus.FIXED, provenance=prov)
        for pid, v, u in (("phys.mw", 412.5, "g/mol"), ("phys.logp", 2.4, "Log Units"), ("bind.fu", 0.03, None),
                          ("phys.solubility.ref", 0.2, "mg/ml"), ("phys.pka.base.0", 8.9, None),
                          ("elim.hepatic.total.plasma_clearance", 5.0, "ml/min/kg"))), calculated_permeability()))


@pytest.mark.req("T-50")
def test_the_rooms_food_effect_keeps_fed_studies_out_of_the_fit_when_the_brief_has_none_a_person_set():
    brief = empty_brief("Exampleamide", by="u1")
    brief = agent_set(brief, "qoi.applications", value=["APP-11"], unit=None, citations=(), status=FieldStatus.DRAFTED,
                      confidence=None, by="code:start-reading")                # a draft no person confirmed
    without = structure_from_brief(brief)
    assert not without.food_effect_in_question and without.application_codes == ()
    room = _food_room()
    structure = structure_from_brief(brief, room=room)
    assert structure.food_effect_in_question and structure.applications_from_room
    assert structure.application_codes == ("APP-12",) and structure.room_applications == ("APP-12",)
    assert effective_applications(brief, room) == ({"APP-12"}, True)
    cpf = _cpf()
    fed = {s.study_id for s in build_default(cpf, ROWS, without).studies if s.study_class == StudyClass.PO_FED.value}
    plan_without = build_default(cpf, ROWS, without.model_copy(update={"model_risk": "medium"}))
    plan_with = build_default(cpf, ROWS, structure.model_copy(update={"model_risk": "medium"}))
    assert fed == {"fed-50", "fed-100"}
    assert any(plan_without.placements[s].role in ("S1", "S2", "S3") for s in fed)    # without it, a fed study trains
    assert all(plan_with.placements[s].role not in ("S1", "S2", "S3") for s in fed)    # MS-01 rule 5 with the room's
    assert not [v for v in validate(plan_with, cpf, ROWS) if v.rule == "room-applications"]


@pytest.mark.req("T-50")
def test_a_persons_applications_win_and_the_plan_warns_where_the_room_differs():
    brief = _person(empty_brief("Exampleamide", by="u1"), "qoi.applications", ["APP-14"])
    room = _food_room(arms=())
    structure = structure_from_brief(brief, room=room).model_copy(update={"model_risk": "medium"})
    assert not structure.food_effect_in_question and not structure.applications_from_room
    assert structure.application_codes == ("APP-14",) and structure.room_applications == ("APP-12",)
    cpf = _cpf()
    plan = build_default(cpf, ROWS, structure)
    (warning,) = [v for v in validate(plan, cpf, ROWS) if v.rule == "room-applications"]
    assert warning.severity == "warning" and warning.message == (
        "The Data room's question is for APP-12; the plan's applications are APP-14 (the brief's, set by a person on "
        "Start)")
    assert warning in blocking(validate(plan, cpf, ROWS))                  # acknowledged, it is a limitation


@pytest.mark.req("T-50")
def test_the_plan_warns_where_ms01_places_a_study_the_room_plans_otherwise():
    structure = Structure(model_risk="medium", room_roles={"po-10": "verification", "po-50": "calibration"})
    cpf = _cpf()
    plan = build_default(cpf, ROWS, structure)
    roles = {s: p.role for s, p in plan.placements.items()}
    warned = {v.target: v.message for v in validate(plan, cpf, ROWS) if v.rule == "room-roles"}
    expected = {sid for sid, room in (("po-10", "verification"), ("po-50", "calibration"))
                if (room == "calibration") != (roles[sid] in ("S1", "S2", "S3"))}
    assert set(warned) == expected and expected
    sid = next(iter(expected))
    assert warned[sid].startswith(f"{sid}: the Data room's plan uses it for ") and "MS-01 §3.3" in warned[sid]


# --- B6: the MAP's limitations -----------------------------------------------------------------------------------------


@pytest.mark.req("T-50")
def test_the_maps_limitations_name_the_rooms_decisions_requests_nca_findings_and_blq_convention():
    room = _food_room(decisions=(
        DecisionLine(id="population:EX-01", title="Population for EX-01", chosen="Asian (Tanaka 1996)", suggested=True,
                     waiting=False, reason="", why="the study's subjects are Asian", by="Dr Modeller"),
        DecisionLine(id="analysis-set:EX-01", title="Analysis set for EX-01", chosen="Completed: 7 subjects",
                     suggested=False, waiting=False, reason="the client's statistical set", by="Dr Modeller"),
        # D1 (plan 2026-11-26 §9, slice 5b): left for Inputs, the room's suggestion sent there as a proposal
        DecisionLine(id="meal:EX-01", title="Meal template for EX-01", chosen="High-fat breakfast", suggested=True,
                     waiting=False, why="the composition says high-fat", on_inputs=True)),
        open_requests=(RequestLine(id="D-01", area="D", title="Subject 3: every concentration below the LLOQ",
                                   why="confirm the dose was taken", required=True),
                       RequestLine(id="C-05", area="C", title="Solid form", why="Usually needed for …", required=False)),
        nca_differ=("EX-01: 2 of the client's 30 NCA values are not reproduced",),
        blq=("EX-01: the observed arithmetic mean profiles sent to the model count a concentration below the LLOQ as 0",))
    lines = room_limitations(room)
    assert lines == (
        ("Data room decision, Population for EX-01: Asian (Tanaka 1996) (by Dr Modeller); the room's suggestion: the "
         "study's subjects are Asian"),
        "Data room decision, Analysis set for EX-01: Completed: 7 subjects (by Dr Modeller); the client's statistical set",
        ("Data room proposal, Meal template for EX-01: High-fat breakfast, chosen on Inputs (the study record holds what "
         "was confirmed or changed there); the room's reason: the composition says high-fat"),
        "Open data request D-01 (Data room): Subject 3: every concentration below the LLOQ. confirm the dose was taken",
        "Usually-needed data requests still open in the Data room: C-05",
        "The client's NCA (Data room), EX-01: 2 of the client's 30 NCA values are not reproduced",
        ("Observed mean profiles (Data room), EX-01: the observed arithmetic mean profiles sent to the model count a "
         "concentration below the LLOQ as 0"))
    cpf = _cpf()
    plan = build_default(cpf, ROWS, structure_from_brief(None, room=room).model_copy(update={"model_risk": "medium"}))
    assert plan.structure.room_limitations == lines
    violations = validate(plan, cpf, ROWS)
    assert all(line in map_limitations(plan, violations) for line in lines)
    acknowledged = plan.model_copy(update={"acknowledged": {v.id: "accepted (u1)" for v in violations if v.severity == "warning"}})
    assert all(line in map_from_plan(acknowledged, cpf, ROWS).split_limitations for line in lines)


def test_the_live_rooms_nca_findings_reach_the_basis(ws):
    view = room_view(DataRoomStore(ws))
    (study,) = view.studies
    nca = tuple(n.model_copy(update={"tiers": {**n.tiers, "auc_t": "differ"}}) if n.subject == "2" else n for n in study.nca)
    rep = NcaReproduction(settings=NcaSettings(integration="linear", time_basis="nominal", blq="0", lambda_z="best"),
                          compared=30, differ=2, tiers="≤ 1 % pass; > 5 % differ")
    changed = view.model_copy(update={"studies": (study.model_copy(update={"nca": nca, "nca_reproduction": rep}),)})
    (line,) = basis_from_view(changed).nca_differ
    assert line.startswith("EX-01: 2 of the client's 30 NCA values are not reproduced by the Data room's NCA under any "
                           "setting tried (subject 2 period ") and "auc_t" in line and line.endswith("(tiers: ≤ 1 % pass; > 5 % differ)")


# --- B8: the VBE panel -------------------------------------------------------------------------------------------------


def test_the_vbe_panel_is_offered_the_rooms_formulations_and_observed_be_never_saved(ws):
    from pbpk_domain.vbe import between_subject_cv

    room = room_basis(ws)
    offered = vbe_suggestion(room, {"Refamide_100_mg", "Exampleamide_100_mg"})
    assert offered["test_formulation"]["value"] == "Exampleamide_100_mg" and offered["test_formulation"]["available"]
    assert "also Exampleamide 100 mg reformulated (reformulated)" in offered["test_formulation"]["source"]
    assert offered["reference_formulation"] == {"value": "Refamide_100_mg", "available": True, "source": (
        "the Data room's question card: Refamide 100 mg (reference), the CPF formulation Refamide_100_mg once sent")}
    # once the reformulated tablet is in the CPF it is the arm the VBE predicts (the question asks about it); the tested
    # product stays named beside it
    sent = vbe_suggestion(room, {"Refamide_100_mg", "Exampleamide_100_mg", "Exampleamide_100_mg_reformulated"})
    assert sent["test_formulation"]["value"] == "Exampleamide_100_mg_reformulated" and sent["test_formulation"]["available"]
    assert sent["test_formulation"]["source"].endswith("; also Exampleamide 100 mg (test)")
    # the observed BE summary, from the room's own NCA paired by subject in the analysis set sent
    view = room_view(DataRoomStore(ws))
    (study,) = view.studies
    members = set(next(s.subjects for s in study.sets if s.name == "modeling"))
    pairs = {n.subject: {} for n in study.nca if n.subject in members}
    for n in study.nca:
        if n.subject in members:
            pairs[n.subject][n.treatment] = n.auc_inf
    t = [v["B"] for v in pairs.values() if v.get("A") and v.get("B")]
    auc = offered["observed_be"]["metrics"]["AUC_inf"]
    # the GMR and CI are the room's own BE of the set sent (the 2×2 crossover, AUC on the AUC set), as the Data room
    # shows them, not a second paired computation (T36: the two disagreed)
    (room_auc,) = [b for b in study.be if b.source == "ours" and b.metric == "auc_inf" and b.analysis_set == "modeling"]
    assert auc["n"] == room_auc.n and auc["gmr"] == round(room_auc.gmr_percent / 100, 4)
    assert (auc["ci_low"], auc["ci_high"]) == (round(room_auc.ci_low_percent / 100, 4), round(room_auc.ci_high_percent / 100, 4))
    complete = set(next(s.subjects for s in study.sets if s.name == "auc"))
    r_auc = [v["A"] for s, v in pairs.items() if s in complete and v.get("A") and v.get("B")]
    assert len(t) == 6 and len(r_auc) == 5 and auc["between_subject_cv_percent"] == round(between_subject_cv(r_auc), 1)
    assert "the Data room's bioequivalence in the proposed modeling set (2x2 crossover analysis" in offered["observed_be"]["source"]
    # a formulation the CPF does not hold yet is offered, said so; nothing without a confirmed room
    assert not vbe_suggestion(room, set())["test_formulation"]["available"]
    assert vbe_suggestion(None, set()) is None and vbe_suggestion(room.model_copy(update={"confirmed": False}), set()) is None


@pytest.mark.req("T-50")
def test_the_review_pins_the_suggestion_on_the_vbe_application_only(ws):
    room = room_basis(ws)
    cpf = _cpf()
    structure = structure_from_brief(None, room=room).model_copy(update={"model_risk": "medium"})
    assert structure.application_codes == ("APP-11", "APP-14") and [a.template for a in structure.applications] == [
        "vbe-crossover"]
    plan = build_default(cpf, ROWS, structure)
    [vbe] = review_applications(plan, cpf, validate(plan, cpf, ROWS), room=room)["pinned"]
    values = {i["id"]: i["value"] for i in vbe["inputs"]}
    assert values["test_formulation"] is None and values["observed_be"] is None           # suggested, never saved
    assert vbe["suggested"]["test_formulation"]["value"] == "Exampleamide_100_mg_reformulated"   # the arm the question asks about
    [plain] = review_applications(plan, cpf, validate(plan, cpf, ROWS))["pinned"]
    assert plain["suggested"] is None


# --- after a send, the snapshot ---------------------------------------------------------------------------------------


def _send(ws: Workspace, pub_id: str, *, keep_snapshot: bool = True) -> dict:
    """A send's record, as "Send to the model" writes it (without the evidence and datasets the registers take)."""
    from modeler_project.dataroom.publish import plan_publication, publication_basis, publication_record

    store = DataRoomStore(ws)
    view = room_view(store)
    plan = plan_publication(view, by="u1", ws=ws)
    basis = publication_basis(view, plan, hidden=None, readings={}, question=store.question_record())
    if not keep_snapshot:                           # a send recorded before the snapshot was kept (format 1)
        basis = {k: v for k, v in basis.items() if k != "room_basis"} | {"format": "dataroom-publication-basis/1"}
    record = publication_record(pub_id, basis=basis, plan=plan, written={"evidence": 0, "datasets": 0, "skipped": 0,
                                                                        "superseded": 0}, by="u1", reason="sent")
    store.put_publication(pub_id, record)
    return record


def test_after_a_send_the_brief_plan_and_map_read_what_was_sent_until_the_next_send(ws):
    store = DataRoomStore(ws)
    assert room_basis(ws).source == "live"
    record = _send(ws, "pub-20261124T100000Z-aaaaaa")
    sent = room_basis(ws)
    assert (sent.source, sent.basis_sha256) == ("snapshot", record["basis_sha256"])
    assert sent.model_dump(exclude={"source", "basis_sha256"}) == basis_from_view(room_view(store)).model_dump(
        exclude={"source", "basis_sha256"})
    # a decision changed in the room after the send: the plan's basis keeps what was sent; the live card read follows
    population = next(d for d in room_view(store).decisions if d.id.startswith("population:"))
    other = next(o.id for o in population.options if o.id != population.suggested)
    store.decide(population.id, other, by="Dr Modeller", reason="changed after the send")
    assert room_basis(ws).decisions == sent.decisions
    assert room_basis(ws, full=False).source == "live"
    (line, *_rest) = room_limitations(room_basis(ws))
    assert line.startswith("Data room: what the MAP takes from the Data room is what was sent") and \
        record["basis_sha256"][:12] in line
    # the next send carries the change
    _send(ws, "pub-20261124T110000Z-bbbbbb")
    assert room_basis(ws).decisions != sent.decisions
    assert any("changed after the send" in d.reason for d in room_basis(ws).decisions)


def test_a_send_recorded_before_the_snapshot_was_kept_reads_the_live_room(ws):
    _send(ws, "pub-20261124T100000Z-cccccc", keep_snapshot=False)
    assert room_basis(ws).source == "live"
    assert not any(line.startswith("Data room: what the MAP") for line in room_limitations(room_basis(ws)))


def test_one_question_card_confirmed_once_is_confirmed_on_start_and_a_persons_word_is_kept(ws):
    """The owner's D3 (2026-11-27; plan 2026-11-27-one-way-in step 4): one question card. Confirming the Data room's card
    confirms the room's drafts of the question and the context of use on Start, as the person who confirmed the card,
    so Start does not ask again; a value a person set on Start stays theirs."""
    from modeler_project.brief_from_room import confirm_card_in_brief

    save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="project started")
    draft_brief_from_room(ws, by="Dr Modeller")
    confirmed = confirm_card_in_brief(ws, by="Dr Modeller")
    brief = ProjectBrief.from_content(ws.latest(ArtifactKind.BRIEF, BRIEF_ID).content)
    for path in confirmed:
        record = brief.get(path)
        assert (record.status, record.by) == (FieldStatus.CONFIRMED, "Dr Modeller")
    assert "qoi.text" in confirmed and brief.get("qoi.text").value == QUESTION.question
    assert not any(p.startswith("Question of interest") for p in start_problems(brief))
    assert confirm_card_in_brief(ws, by="Dr Modeller") == []                 # once: nothing left to confirm

    # a person's own question on Start is never confirmed over, nor changed
    other = _room(ws.store.root / "other")
    mine = _person(empty_brief("Exampleamide", by="u1"), "qoi.text", "Predict exposure of the 50 mg tablet")
    save_brief(other, mine, actor="u1", reason="project started")
    draft_brief_from_room(other, by="Dr Modeller")
    assert "qoi.text" not in confirm_card_in_brief(other, by="Dr Modeller")
    kept = ProjectBrief.from_content(other.latest(ArtifactKind.BRIEF, BRIEF_ID).content).get("qoi.text")
    assert (kept.value, kept.status) == ("Predict exposure of the 50 mg tablet", FieldStatus.EDITED)


def test_the_send_to_the_model_waits_for_start_and_a_project_with_no_brief_has_no_start(ws):
    """The owner's D4 (2026-11-27; plan 2026-11-27-one-way-in step 5): Start's lock moves from opening Inputs to sending
    to the model. Data is looked at and confirmed while Start is open; the send waits until Start is finished."""
    from modeler_project.dataroom import DataRoomStore
    from modeler_project.dataroom.publish import plan_publication

    view = room_view(DataRoomStore(ws))
    assert not any(b.startswith("Start is not finished") for b in plan_publication(view, by="u1", ws=ws).blocked)
    save_brief(ws, empty_brief("Exampleamide", by="u1"), actor="u1", reason="project started")
    waiting = [b for b in plan_publication(view, by="u1", ws=ws).blocked if b.startswith("Start is not finished")]
    assert len(waiting) == 1 and "Question of interest" in waiting[0]
