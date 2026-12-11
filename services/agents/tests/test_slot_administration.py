"""The Administration slot agent (T39; T16 part 2): route, regimen and infusion time as T14's candidates (value, unit,
quote, file, reason), names and units from the catalog (0.3, harvested from the OSP golden files); the dose is not
proposed here (the Compound agent's, with the salt rule). Scripted answers; no paid model is called; the delivery is
synthetic."""

from __future__ import annotations

import json
from typing import Any

import pytest

from modeler_agents.dataroom.stages import _used_files
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import administration as adm
from modeler_agents.slots import stage
from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T-47")

PROTOCOL = ("# Study design\n\nExampliprazole 40 mg was given as an intravenous infusion over 30 min, twice daily "
            "for 5 days (10 doses).\nBlood samples were taken up to 24 h after the last dose.\n")
ORAL = "# Study design\n\nA single oral dose of 100 mg was given with 240 mL of water.\n"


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
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name="submit_administration",
                                                           arguments=answer, raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


def _store(tmp_path, name: str, text: str) -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.add_upload(name, text.encode(), by="user:m")
    read_uploads(store, use_ocr=False)
    return store


Q = ("Exampliprazole 40 mg was given as an intravenous infusion over 30 min, twice daily for 5 days (10 doses).")
ROUTE = {"slot_id": adm.ROUTE, "value": "iv_infusion", "file": "p.md", "quote": Q, "reason": "the study design"}
DOSES = {"slot_id": adm.DOSES, "value": 10, "file": "p.md", "quote": Q, "reason": "ten doses stated"}
INTERVAL = {"slot_id": adm.INTERVAL, "value": 12, "unit": "h", "file": "p.md", "quote": Q, "reason": "twice daily"}
INFUSION = {"slot_id": adm.INFUSION, "value": 30, "unit": "min", "file": "p.md", "quote": Q, "reason": "over 30 min"}
DOSE = {"slot_id": "administration.dose", "value": 40, "unit": "mg", "file": "p.md", "quote": Q, "form": "base",
        "reason": "the dose"}


def _by_slot(got):
    return {c.slot_id: c for c in got}


def test_route_and_regimen_with_their_quotes_and_an_infusion_time_with_its_unit(tmp_path):
    store = _store(tmp_path, "p.md", PROTOCOL)
    # T85: the agent reads the room's frozen facts, here the reading's regimen fact of the protocol's line
    sha = store.files()[0].sha256
    store.put_extraction(Extraction(file="p.md", facts=[Fact(field="study.regimen", value="twice daily", quote=Q)]), sha,
                         agent={"agent": "reader", "model": "recorded"})
    model = Scripted([{"slots": [ROUTE, DOSES, INTERVAL, INFUSION, DOSE]}, {"slots": [ROUTE, DOSES, INTERVAL, INFUSION]}])
    got = _by_slot(adm.run_administration(store, model, actor="user:m", facts=stage.slot_facts(store, withheld=set())))

    assert "administration.dose" not in got  # the Compound agent's
    assert "the dose is the Compound agent's" in model.seen[0]
    assert model.seen[-1] == "saved"
    route = got[adm.ROUTE]
    assert route.value == "iv_infusion" and route.quote == Q and route.file == "p.md" and route.page
    assert got[adm.DOSES].value == 10 and got[adm.DOSES].quote == Q
    assert got[adm.INTERVAL].value == 12 and got[adm.INTERVAL].unit == "h" and "12 h between doses" in got[adm.INTERVAL].reason
    assert got[adm.INFUSION].value == 30 and got[adm.INFUSION].unit == "min" and got[adm.INFUSION].quote == Q
    stored = store.slot_candidates("administration")
    assert stored["agent"]["prompt"] == adm.PROMPT_VERSION
    assert {c["slot_id"] for c in stored["candidates"]} == {adm.ROUTE, adm.DOSES, adm.INTERVAL, adm.INFUSION}


def test_the_slots_are_the_catalogs_without_the_dose():
    ids = [s.id for s in adm.administration_slots()]
    assert ids == [adm.ROUTE, adm.INTERVAL, adm.DOSES, adm.INFUSION]
    by = {s.id: s for s in adm.administration_slots()}
    assert (by[adm.INFUSION].pksim_name, by[adm.INFUSION].unit) == ("Infusion time", "min")
    assert (by[adm.INTERVAL].pksim_name, by[adm.INTERVAL].unit) == ("TimeBetweenRepetitions", "h")
    assert by[adm.DOSES].pksim_name == "NumberOfRepetitions"


def _pool(tmp_path, text: str = PROTOCOL, name: str = "p.md"):
    return _used_files(_store(tmp_path, name, text))


def _one(tmp_path, *answers, text: str = PROTOCOL, name: str = "p.md"):
    got, problems = adm.candidates(adm.AdministrationAnswer(slots=list(answers)), _pool(tmp_path, text, name))
    return _by_slot(got), problems


def test_a_single_oral_dose(tmp_path):
    q = "A single oral dose of 100 mg was given with 240 mL of water."
    got, problems = _one(tmp_path, {"slot_id": adm.ROUTE, "value": "oral", "file": "o.md", "quote": q, "reason": "r"},
                         {"slot_id": adm.DOSES, "value": 1, "file": "o.md", "quote": q, "reason": "single"},
                         text=ORAL, name="o.md")
    assert problems == []
    assert got[adm.ROUTE].value == "oral" and got[adm.DOSES].value == 1 and "single dose" in got[adm.DOSES].reason
    assert got[adm.INFUSION].value is None and got[adm.INTERVAL].value is None  # said why, never empty and unnoticed


@pytest.mark.parametrize(("answer", "says"), [
    ({**ROUTE, "value": "iv_bolus"}, "does not say bolus"),
    ({**ROUTE, "value": "oral"}, "the quote says iv, not oral"),
    ({**ROUTE, "value": "intravenous"}, "give one of"),
    ({**ROUTE, "quote": "Blood samples were taken up to 24 h after the last dose."}, "names no route"),
    ({**ROUTE, "quote": "given as an intravenous infusion over 31 min"}, "the quote is not in"),
    ({**INFUSION, "unit": "mg"}, "time's unit"),
    ({**INFUSION, "value": 3}, "not in its quote"),
    ({**DOSES, "value": 2.5}, "whole number"),
    ({**INTERVAL, "value": 24}, "not in its quote"),  # "twice daily" is 12 h, not 24
])
def test_misreadings_are_refused(tmp_path, answer, says):
    got, problems = _one(tmp_path, answer)
    assert any(says in p for p in problems), problems
    assert got[answer["slot_id"]].value is None and says in got[answer["slot_id"]].reason


def test_an_infusion_time_needs_an_infusion_and_a_single_dose_no_interval(tmp_path):
    q = "A single oral dose of 100 mg was given with 240 mL of water."
    got, problems = _one(tmp_path, {"slot_id": adm.ROUTE, "value": "oral", "file": "o.md", "quote": q, "reason": "r"},
                         {"slot_id": adm.DOSES, "value": 1, "file": "o.md", "quote": q, "reason": "single"},
                         {"slot_id": adm.INFUSION, "value": 240, "unit": "min", "file": "o.md", "quote": q, "reason": "x"},
                         {"slot_id": adm.INTERVAL, "value": 100, "unit": "h", "file": "o.md", "quote": q, "reason": "x"},
                         text=ORAL, name="o.md")
    assert got[adm.INFUSION].value is None and got[adm.INTERVAL].value is None
    assert any("an infusion time belongs to an IV infusion; the route given is oral" in p for p in problems)
    assert any("a single dose has no time between doses" in p for p in problems)
    assert got[adm.ROUTE].value == "oral" and got[adm.DOSES].value == 1


# T39 review findings: each a misreading the checks must refuse, or a correct reading they must keep
CENTRE = "# Design\n\nA single-centre, open-label study: 50 mg orally once daily for 14 days.\n"
SWITCH = "# Design\n\nSubjects received 10 mg orally once daily, then 10 mg twice daily from day 8.\n"
DAYS = "# Design\n\nMidazolam 2 mg was given intravenously once daily over 3 days.\n"
BOTH_IV = "# Design\n\nAn intravenous bolus loading dose followed by a 4 h infusion.\n"
TABLE = "# Design\n\n| Infusion duration, minute(s) | 30 |\n"


def _q(text: str) -> str:
    return text.split("\n\n", 1)[1].strip()


def test_single_centre_is_not_a_single_dose(tmp_path):
    q = _q(CENTRE)
    got, problems = _one(tmp_path, {"slot_id": adm.DOSES, "value": 1, "file": "c.md", "quote": q, "reason": "x"},
                         {"slot_id": adm.INTERVAL, "value": 24, "unit": "h", "file": "c.md", "quote": q, "reason": "qd"},
                         text=CENTRE, name="c.md")
    assert got[adm.DOSES].value is None and any("not in its quote" in p for p in problems)
    assert got[adm.INTERVAL].value == 24


def test_a_count_sent_as_text_is_stored_as_a_number_and_checked(tmp_path):
    q = "A single oral dose of 100 mg was given with 240 mL of water."
    got, problems = _one(tmp_path, {"slot_id": adm.DOSES, "value": "1", "file": "o.md", "quote": q, "reason": "r"},
                         {"slot_id": adm.INTERVAL, "value": "100", "unit": "h", "file": "o.md", "quote": q, "reason": "x"},
                         text=ORAL, name="o.md")
    assert got[adm.DOSES].value == 1.0 and isinstance(got[adm.DOSES].value, float)
    assert got[adm.INTERVAL].value is None and any("a single dose has no time between doses" in p for p in problems)


@pytest.mark.parametrize("value", ["inf", "nan"])
def test_a_count_that_is_not_finite_is_refused(tmp_path, value):
    got, problems = _one(tmp_path, {**DOSES, "value": value})
    assert got[adm.DOSES].value is None and any("as a number" in p for p in problems)


def test_a_regimen_lasting_days_is_not_an_infusion(tmp_path):
    q = _q(DAYS)
    got, problems = _one(tmp_path, {"slot_id": adm.ROUTE, "value": "iv_infusion", "file": "d.md", "quote": q,
                                    "reason": "r"}, text=DAYS, name="d.md")
    assert got[adm.ROUTE].value is None and any("does not say it is an infusion" in p for p in problems)


def test_a_quote_with_a_bolus_and_an_infusion_settles_neither(tmp_path):
    q = _q(BOTH_IV)
    for route in ("iv_bolus", "iv_infusion"):
        got, problems = _one(tmp_path, {"slot_id": adm.ROUTE, "value": route, "file": "b.md", "quote": q,
                                        "reason": "r"}, text=BOTH_IV, name="b.md")
        assert got[adm.ROUTE].value is None and any("both a bolus and an infusion" in p for p in problems)


@pytest.mark.parametrize("hours", [24, 12])
def test_every_frequency_the_quote_states_is_read(tmp_path, hours):
    q = _q(SWITCH)
    got, problems = _one(tmp_path, {"slot_id": adm.INTERVAL, "value": hours, "unit": "h", "file": "s.md", "quote": q,
                                    "reason": "r"}, text=SWITCH, name="s.md")
    assert problems == [] and got[adm.INTERVAL].value == hours


def test_a_unit_written_minute_s_is_a_time(tmp_path):
    q = _q(TABLE)
    got, problems = _one(tmp_path, {"slot_id": adm.INFUSION, "value": 30, "unit": "minute(s)", "file": "t.md",
                                    "quote": q, "reason": "r"}, text=TABLE, name="t.md")
    assert problems == [] and got[adm.INFUSION].value == 30 and got[adm.INFUSION].unit == "minute(s)"
