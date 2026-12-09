"""The Events slot agent (T40; T16 part 3): a meal (its kind, its time relative to the dose) and a co-administered drug
(its name, dose and start relative to the dose) as T14's candidates (value, unit, quote, file, reason), the slots the
catalog's (0.4, harvested from the OSP golden files). No event is invented where the files state none. Scripted
answers; no paid model is called; the delivery is synthetic."""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.dataroom.stages import _used_files
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import events as ev
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

FED = "Exampliprazole 40 mg was given 30 min after the start of a high-fat breakfast."
DDI = "On day 4, itraconazole 200 mg was given 1 h before exampliprazole."
PROTOCOL = f"# Study design\n\n{FED}\n\n# Interaction arm\n\n{DDI}\n"
FASTED = "# Study design\n\nSubjects fasted overnight; exampliprazole 40 mg was given with 240 mL of water.\n"


class Scripted:
    provider, model = "scripted", "v1"

    def __init__(self, answers: list[dict[str, Any]]):
        self.answers = list(answers)
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        last = messages[-1]
        if last["role"] == "tool":
            self.seen.append(last["content"])
            if last["content"] == "saved" or not self.answers:
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        answer = self.answers.pop(0)
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name="submit_events",
                                                           arguments=answer, raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _store(tmp_path, name: str, text: str) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload(name, text.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    return store


KIND = {"slot_id": ev.MEAL_KIND, "value": "high_fat_breakfast", "file": "p.md", "quote": FED, "reason": "fed arm"}
MEAL_TIME = {"slot_id": ev.MEAL_TIME, "value": -30, "unit": "min", "file": "p.md", "quote": FED,
             "reason": "dosed 30 min after the breakfast started"}
DRUG = {"slot_id": ev.DRUG, "value": "itraconazole", "file": "p.md", "quote": DDI, "reason": "the perpetrator"}
CO_DOSE = {"slot_id": ev.CO_DOSE, "value": 200, "unit": "mg", "file": "p.md", "quote": DDI, "reason": "its dose"}
CO_TIME = {"slot_id": ev.CO_TIME, "value": -1, "unit": "h", "file": "p.md", "quote": DDI, "reason": "1 h before"}


def _by_slot(got):
    return {c.slot_id: c for c in got}


def test_a_meal_and_a_coadministered_drug_with_their_quotes_and_times(tmp_path):
    store = _store(tmp_path, "p.md", PROTOCOL)
    wrong_sign = {**MEAL_TIME, "value": 30}
    model = Scripted([{"slots": [KIND, wrong_sign, DRUG, CO_DOSE, CO_TIME]},
                      {"slots": [KIND, MEAL_TIME, DRUG, CO_DOSE, CO_TIME]}])
    got = _by_slot(ev.run_events(store, model, actor="user:m"))

    assert "before the dose" in model.seen[0]  # the sign sent back: the meal started before the dose
    assert model.seen[-1] == "saved"
    kind = got[ev.MEAL_KIND]
    assert kind.value == "high_fat_breakfast" and kind.quote == FED and kind.file == "p.md" and kind.page
    meal = got[ev.MEAL_TIME]
    assert meal.value == -30 and meal.unit == "min" and meal.quote == FED and "before the dose" in meal.reason
    assert got[ev.DRUG].value == "itraconazole" and got[ev.DRUG].quote == DDI
    assert got[ev.CO_DOSE].value == 200 and got[ev.CO_DOSE].unit == "mg" and got[ev.CO_DOSE].quote == DDI
    assert got[ev.CO_TIME].value == -1 and got[ev.CO_TIME].unit == "h"
    stored = store.slot_candidates("events")
    assert stored["agent"]["prompt"] == ev.PROMPT_VERSION
    assert {c["slot_id"] for c in stored["candidates"]} == {ev.MEAL_KIND, ev.MEAL_TIME, ev.DRUG, ev.CO_DOSE, ev.CO_TIME}


def test_no_event_is_invented_where_the_files_state_none(tmp_path):
    store = _store(tmp_path, "f.md", FASTED)
    quote = "Subjects fasted overnight; exampliprazole 40 mg was given with 240 mL of water."
    invented = {"slots": [{"slot_id": ev.MEAL_KIND, "value": "standard", "file": "f.md", "quote": quote, "reason": "r"},
                          {"slot_id": ev.MEAL_TIME, "value": 0, "unit": "h", "file": "f.md", "quote": quote,
                           "reason": "given with"}]}
    silent = {"slots": [{"slot_id": s.id, "value": None, "reason": "the files state no meal and no other drug"}
                        for s in ev.events_slots()]}
    model = Scripted([invented, silent])
    got = ev.run_events(store, model, actor="user:m")

    assert "states no meal" in model.seen[0] and "names no meal" in model.seen[0]
    assert [c.value for c in got] == [None] * 5 and all("state no meal" in c.reason for c in got)


def test_the_slots_are_the_catalogs():
    by = {s.id: s for s in ev.events_slots()}
    assert list(by) == [ev.MEAL_KIND, ev.MEAL_TIME, ev.DRUG, ev.CO_DOSE, ev.CO_TIME]
    assert (by[ev.CO_DOSE].pksim_name, by[ev.CO_DOSE].unit) == ("InputDose", "mg")
    assert (by[ev.CO_TIME].pksim_name, by[ev.CO_TIME].unit) == ("Start time", "h")
    assert "Meal: High-fat breakfast (Human)" in by[ev.MEAL_KIND].names_from


def _one(tmp_path, *answers, text: str = PROTOCOL, name: str = "p.md", modelled: str = "exampliprazole"):
    pool = _used_files(_store(tmp_path, name, text))
    got, problems = ev.candidates(ev.EventsAnswer(slots=list(answers)), pool, modelled=modelled)
    return _by_slot(got), problems


@pytest.mark.parametrize(("answers", "slot", "says"), [
    ([{**KIND, "value": "standard"}], ev.MEAL_KIND, "says high-fat"),
    ([{**KIND, "value": "lunch"}], ev.MEAL_KIND, "give one of"),
    ([KIND, {**MEAL_TIME, "value": 30}], ev.MEAL_TIME, "before the dose"),
    ([KIND, {**MEAL_TIME, "value": -3}], ev.MEAL_TIME, "not in its quote"),
    ([KIND, {**MEAL_TIME, "unit": "mg"}], ev.MEAL_TIME, "time's unit"),
    ([KIND, {**MEAL_TIME, "quote": DDI}], ev.MEAL_TIME, "names no meal"),
    ([MEAL_TIME], ev.MEAL_TIME, "with no meal"),
    ([{**DRUG, "value": "ketoconazole"}], ev.DRUG, "does not name"),
    ([DRUG, {**CO_DOSE, "unit": "h"}], ev.CO_DOSE, "dose's unit"),
    ([DRUG, {**CO_DOSE, "value": 20}], ev.CO_DOSE, "not in its quote"),
    ([CO_DOSE], ev.CO_DOSE, "with no co-administered drug"),
    ([DRUG, {**CO_DOSE, "quote": FED, "value": 40}], ev.CO_DOSE, "does not name the co-administered drug"),
    ([DRUG, {**CO_TIME, "value": 1}], ev.CO_TIME, "before the dose"),
    ([{**DRUG, "value": "Exampliprazole"}], ev.DRUG, "is the drug modelled"),
    ([KIND, {**MEAL_TIME, "value": -40}], ev.MEAL_TIME, "as a time"),  # 40 is the dose (40 mg), not a time
    ([DRUG, {**CO_DOSE, "value": 4}], ev.CO_DOSE, "as a dose"),  # 4 is "day 4"
])
def test_misreadings_are_refused(tmp_path, answers, slot, says):
    got, problems = _one(tmp_path, *answers)
    assert any(says in p for p in problems), problems
    assert got[slot].value is None and says in got[slot].reason


def test_with_food_states_zero_and_a_post_dose_meal_is_after(tmp_path):
    text = "# Design\n\nExampliprazole was taken with a standard breakfast. Lunch was served 4 h post-dose.\n"
    with_food = "Exampliprazole was taken with a standard breakfast."
    lunch = "Lunch was served 4 h post-dose."
    got, problems = _one(tmp_path, {**KIND, "value": "standard", "quote": with_food},
                         {**MEAL_TIME, "value": 0, "unit": "h", "quote": with_food}, text=text)
    assert problems == [] and got[ev.MEAL_TIME].value == 0 and "state 0" in got[ev.MEAL_TIME].reason
    got, problems = _one(tmp_path, {**KIND, "value": "standard", "quote": lunch},
                         {**MEAL_TIME, "value": -4, "unit": "h", "quote": lunch}, text=text)
    assert any("after the dose" in p for p in problems)


def test_a_sign_code_cannot_read_is_flagged_for_a_person(tmp_path):
    text = "# Design\n\nA high-fat breakfast and exampliprazole were 2 h apart.\n"
    q = "A high-fat breakfast and exampliprazole were 2 h apart."
    got, problems = _one(tmp_path, {**KIND, "quote": q}, {**MEAL_TIME, "value": -2, "unit": "h", "quote": q}, text=text)
    assert problems == [] and got[ev.MEAL_TIME].value == -2 and "check the sign" in got[ev.MEAL_TIME].reason


def _text(*sentences: str) -> str:
    return "# Design\n\n" + "\n\n".join(sentences) + "\n"


def test_zero_is_refused_when_the_quote_states_a_time(tmp_path):
    co = "Itraconazole 200 mg was co-administered 1 h before exampliprazole on day 4."
    got, problems = _one(tmp_path, {**DRUG, "quote": co}, {**CO_TIME, "value": 0, "quote": co}, text=_text(co))
    assert got[ev.CO_TIME].value is None and any("at the dose" in p for p in problems)
    fed = "Subjects were fed a standard lunch 4 h post-dose."
    got, problems = _one(tmp_path, {**KIND, "value": "standard", "quote": fed},
                         {**MEAL_TIME, "value": 0, "unit": "h", "quote": fed}, text=_text(fed))
    assert got[ev.MEAL_TIME].value is None and problems


@pytest.mark.parametrize("sentence", [
    "Exampliprazole was taken with water. Lunch was served 4 h after breakfast.",
    "Exampliprazole was dosed at 08:00 and the following breakfast was served 2 h later.",
    "Breakfast was served 2 h after an overnight fast.",
])
def test_an_order_not_tied_to_the_dose_gives_no_sign(tmp_path, sentence):
    hours = 4 if "4 h" in sentence else 2
    got, problems = _one(tmp_path, {**KIND, "value": "standard", "quote": sentence},
                         {**MEAL_TIME, "value": hours, "unit": "h", "quote": sentence}, text=_text(sentence))
    assert problems == [] and got[ev.MEAL_TIME].value == hours and "check the sign" in got[ev.MEAL_TIME].reason


def test_the_modelled_drugs_dose_is_not_the_coadministered_dose(tmp_path):
    q = "Itraconazole 200 mg was given 1 h before exampliprazole 40 mg."
    answer = ev.EventsAnswer(slots=[{**DRUG, "quote": q}, {**CO_DOSE, "value": 40, "quote": q},
                                    {**CO_DOSE, "value": 200, "quote": q}, {**CO_TIME, "quote": q}])
    every, problems = ev.candidates(answer, _used_files(_store(tmp_path, "p.md", _text(q))), modelled="exampliprazole")
    got = _by_slot(every)
    assert [c.value for c in every if c.slot_id == ev.CO_DOSE] == [200]
    assert any("sits by the drug modelled" in p for p in problems)
    assert got[ev.CO_TIME].value == -1 and "as the quote's words say" in got[ev.CO_TIME].reason
