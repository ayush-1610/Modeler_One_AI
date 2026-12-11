"""The Administration slot agent (T39; T16 part 2; plan 2026-12-05 slot-first Data room, decisions 1, 3, 4; T85).

Given the Administration building block's slots other than the dose (the dose is the Compound agent's, worked out by
code with the salt rule: `slots.compound`) and the facts the room's frozen reading holds (T85: `slots.stage.slot_facts`,
the facts of `FIELDS` only; no file tool, spec 2026-12-10 §5.6), the model answers through one submit tool, T14's
shape: per slot a value, its unit, the quote (a fact's) it is written in, the file and a plain-English reason. Code
checks each answer and sends problems back to the model; the slots, PK-Sim names and units are the catalog's (0.3,
harvested from the OSP golden files: the protocol's ApplicationType, TimeBetweenRepetitions, NumberOfRepetitions,
Infusion time).

Checked in code, never by the model:
- the quote is a fact's of the file named (`compound.FactPool`): the agent proposes only what the reading found;
- the route is one of the study record's routes (oral, iv_bolus, iv_infusion, other) and its quote says it: the words
  name that route (`dataroom.administration.route_of`), and an IV route says which: an infusion (or its duration) or a
  bolus, not both. A quote naming both IV and oral words, or no route, is refused;
- a time (infusion time, time between doses) is stated in its quote with a time unit; "once daily" and "twice daily"
  state 24 h and 12 h (PK-Sim's DosingInterval DI_24 and DI_12_12), no other frequency word is read for a number;
- the number of doses is a whole number of at least 1, written in its quote ("single dose" states 1);
- the answer agrees with itself: an infusion time only with an IV-infusion route, a time between doses only with more
  than one dose;
- the misreadings `misread` names (an exponent lost, a test condition read as the value, one value twice) as T14/T16.
Output: candidates stored in the Data room (`DataRoomStore.put_slot_candidates`); nothing here writes the CPF.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from modeler_agents.dataroom.stages import _loop
from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_agents.slots import misread
from modeler_agents.slots.compound import (
    DOSE_SLOT,
    NOT_ASKED,
    AnyPool,
    FactPool,
    SlotAnswer,
    SlotCandidate,
    _checked,
    _facts_text,
    _for,
    _locate,
    _not_quoted,
    per_slot,
    store_candidates,
)
from modeler_project.dataroom.administration import infusion_minutes, route_of
from modeler_project.dataroom.model import CheckedFact
from modeler_project.dataroom.store import DataRoomStore
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

BLOCK = "administration"
STAGE = "slots.administration"
PROMPT_VERSION = "slots-administration-2"    # T85: the frozen facts, not the files
ROUTE = "administration.route"
INTERVAL = "administration.dosing_interval"
DOSES = "administration.number_of_doses"
INFUSION = "administration.infusion_time"
ROUTES = ("oral", "iv_bolus", "iv_infusion", "other")
_TIMES = {INTERVAL, INFUSION}
# a time unit as files write it, "minute(s)" and "day(s)" (PK-Sim's own) included
_TIME_UNIT = re.compile(r"^(?:s|sec|seconds?|min|mins|minutes?|h|hr|hrs|hours?|d|days?|weeks?)(?:\(s\))?$", re.IGNORECASE)
_INFUSION_WORDS = re.compile(r"(?i)\binfus\w*")  # or a duration in minutes or hours (`infusion_minutes`)
_BOLUS_WORDS = re.compile(r"(?i)\bbolus\b|\b(?:i\.?v\.?|intravenous)\s+push\b")
# a single dose in so many words: "single dose", "single oral dose", "one dose"; not "single-centre", "single-blind" or
# "single ascending dose"
_SINGLE = re.compile(r"(?i)\bsingle[- ](?:(?:oral|iv|i\.v\.|intravenous)\s+)?(?:dose|administration)\b|\bone\s+dose\b")
# the frequency words whose time between doses is PK-Sim's own named DosingInterval (golden: DI_24, DI_12_12)
_FREQUENCY = ((re.compile(r"(?i)\bonce[- ](?:a[- ])?daily\b|\bonce\s+a\s+day\b|\bq\.?d\.?\b|\bevery\s+day\b"), 24.0),
              (re.compile(r"(?i)\btwice[- ](?:a[- ])?daily\b|\btwice\s+a\s+day\b|\bb\.?i\.?d\.?\b"), 12.0))
_HOURS = re.compile(r"^(?:h|hr|hrs|hours?)(?:\(s\))?$", re.IGNORECASE)
# T85: the fact fields (the reading checklists' items) each slot is read from
FIELDS: dict[str, tuple[str, ...]] = {
    ROUTE: ("study.route",),
    INTERVAL: ("study.regimen", "study.design"),
    DOSES: ("study.regimen", "study.design"),
    INFUSION: ("study.route", "study.regimen"),
}


class AdministrationAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[SlotAnswer]


def administration_slots() -> tuple[Slot, ...]:
    """The Administration block's slots, the dose excepted (the Compound agent's, with the salt rule), catalog order."""
    return tuple(s for s in slot_catalog.catalog().slots if s.building_block == BLOCK and s.id != DOSE_SLOT)


def _route(answer: SlotAnswer, slot: Slot, pool: AnyPool) -> tuple[SlotCandidate | None, list[str]]:
    """The route as the study record's word, when its quote says that route (and, for IV, an infusion or a bolus)."""
    where = slot.id
    if answer.value is None:
        return SlotCandidate(slot_id=slot.id, value=None, reason=answer.reason or "not given in the pool"), []
    value = str(answer.value).strip().lower()
    if value not in ROUTES:
        return None, [f"{where}: give one of {', '.join(ROUTES)}, not {answer.value!r}"]
    if answer.file not in pool:
        return None, [f"{where}: no file {answer.file!r} in the pool"]
    found = _locate(pool, answer.file, answer.quote)
    if found is None:
        return None, [f"{where}: {_not_quoted(pool, answer.file)}"]
    said = route_of(answer.quote)
    if said == "both":
        return None, [f"{where}: the quote names both an IV and an oral route: quote the words for this study's route"]
    if said == "":
        return None, [f"{where}: the quote '{answer.quote.strip()}' names no route: quote the words that say it"]
    if said != value.split("_", 1)[0]:
        return None, [f"{where}: the quote says {said}, not {value}"]
    infusion = bool(_INFUSION_WORDS.search(answer.quote)) or infusion_minutes(answer.quote) is not None
    bolus = bool(_BOLUS_WORDS.search(answer.quote))
    if value in ("iv_infusion", "iv_bolus") and infusion and bolus:
        return None, [f"{where}: the quote names both a bolus and an infusion: quote the words for this route only"]
    if value == "iv_infusion" and not infusion:
        return None, [(f"{where}: the quote does not say it is an infusion (or its duration): quote those words, or "
                       "give iv_bolus if it says bolus")]
    if value == "iv_bolus" and not bolus:
        return None, [(f"{where}: the quote does not say bolus: quote those words, or give iv_infusion if they say "
                       "infusion")]
    part, line = found
    return SlotCandidate(slot_id=slot.id, value=value, quote=answer.quote.strip(), file=answer.file, page=part,
                         line=line, reason=answer.reason), []


def _frequency_hours(quote: str) -> set[float]:
    """The times between doses the quote's frequency words state ("once daily, then twice daily" states both)."""
    return {h for pattern, h in _FREQUENCY if pattern.search(quote)}


def _numeric(answer: SlotAnswer, slot: Slot, pool: AnyPool) -> tuple[SlotCandidate | None, list[str]]:
    """A time or a count, checked as T14's (quote, value in it, misreadings), with what only these slots need."""
    where = slot.id
    value = misread.number(answer.value) if answer.value is not None else None
    if answer.value is not None and (value is None or not math.isfinite(value)):
        return None, [f"{where}: give the value as a number"]
    if value is not None:
        answer = answer.model_copy(update={"value": value})  # stored as a number, however the model sent it
    if slot.id in _TIMES and answer.value is not None and not _TIME_UNIT.match(answer.unit.strip()):
        return None, [f"{where}: give the time's unit as the file writes it (min, h, ...), not {answer.unit!r}"]
    worded = None
    if slot.id == DOSES and value is not None:
        if value < 1 or value != int(value):
            return None, [f"{where}: the number of doses is a whole number of at least 1, not {misread.shown(value)}"]
        if value == 1 and _SINGLE.search(answer.quote):
            worded = "single dose"
    if slot.id == INTERVAL and value is not None and _HOURS.match(answer.unit.strip()) \
            and any(abs(value - h) < 1e-9 for h in _frequency_hours(answer.quote)):
        worded = f"{value:g} h between doses"
    if worded is None:
        return _checked(answer, slot, pool)
    # the words state the number ("single dose" is 1, "twice daily" is 12 h): the quote is checked, not its digits
    if answer.file not in pool:
        return None, [f"{where}: no file {answer.file!r} in the pool"]
    found = _locate(pool, answer.file, answer.quote)
    if found is None:
        return None, [f"{where}: {_not_quoted(pool, answer.file)}"]
    part, line = found
    return SlotCandidate(slot_id=slot.id, value=value, unit=answer.unit.strip(), quote=answer.quote.strip(),
                         file=answer.file, page=part, line=line, reason=f"{answer.reason} (the words state {worded})"), []


def _agrees(checked: Sequence[SlotCandidate]) -> list[tuple[str, str]]:
    """What contradicts the answer's own route or count: (slot id, why), each refused."""
    routes = {c.value for c in checked if c.slot_id == ROUTE and c.value is not None}
    counts = {c.value for c in checked if c.slot_id == DOSES and c.value is not None}
    out = []
    if routes and "iv_infusion" not in routes and any(c.slot_id == INFUSION and c.value is not None for c in checked):
        out.append((INFUSION, f"an infusion time belongs to an IV infusion; the route given is {', '.join(sorted(routes))}"))
    if counts == {1.0} and any(c.slot_id == INTERVAL and c.value is not None for c in checked):
        out.append((INTERVAL, "a single dose has no time between doses"))
    return out


def candidates(answer: AdministrationAnswer, pool: AnyPool, slots: Sequence[Slot] | None = None,
               known: misread.Known | None = None) -> tuple[tuple[SlotCandidate, ...], list[str]]:
    """Code's reading of the model's answer: the slots' candidates (checked, misreadings refused, the answer agreeing
    with itself), and a candidate with no value, saying why, for each slot left without one (decision 3)."""
    slots = tuple(slots if slots is not None else administration_slots())
    by_id = {s.id: s for s in slots}
    checked: list[SlotCandidate] = []
    problems: list[str] = []
    refused: dict[str, list[str]] = {}
    for a in answer.slots:
        slot = by_id.get(a.slot_id)
        if a.slot_id == DOSE_SLOT:
            c, why = None, [f"{DOSE_SLOT}: the dose is the Compound agent's (it applies the salt rule); leave it out"]
        elif slot is None:
            c, why = None, [f"{a.slot_id}: no such slot; the slots are listed in the task"]
        elif slot.id == ROUTE:
            c, why = _route(a, slot, pool)
        else:
            c, why = _numeric(a, slot, pool)
        problems += why
        refused.setdefault(a.slot_id, []).extend(w.split(": ", 1)[-1] for w in why)
        if c is not None:
            checked.append(c)
    for slot_id, why in _agrees(checked):
        checked = [c for c in checked if c.slot_id != slot_id]
        problems.append(f"{slot_id}: {why}")
        refused.setdefault(slot_id, []).append(why)
    return per_slot(slots, checked, refused, known), problems


_SYSTEM = """You fill the Administration building block of a PBPK model (PK-Sim) from the facts a reading of the
client's files found: how the drug was given, not how much (the dose is worked out by code; do not submit it).
You are given the slots and the facts, each with its file and its quote. Submit once with submit_administration, one
entry per slot: the value, its unit as written, the quote (the fact's quote, or the part of it that states the value,
copied exactly), the fact's file, and a short plain-English reason. A slot no fact gives: value null, and say so in the
reason. Two studies or two values for one slot: submit both.
- route: one of oral, iv_bolus, iv_infusion, other; the quote must say it (an IV infusion's words or duration, or bolus).
- number of doses: as the fact states it (1 for a single dose); time between doses: as stated, in its unit ("once daily"
  is 24 h, "twice daily" 12 h). Never compute a value from others: give what the fact states.
- infusion time: an IV infusion's duration as stated, with its unit."""


def _task(slots: Sequence[Slot], facts: Sequence[CheckedFact]) -> str:
    lines = ["Slots:"]
    for s in slots:
        lines.append(f"- {s.id}: {s.label}" + (f" [{s.unit}]" if s.unit else ""))
    lines.append("\nFacts the reading found:\n" + _facts_text(facts) if facts else "\nThe reading found no fact for these slots.")
    return "\n".join(lines)


def fill_administration(model: ChatModel, pool: FactPool, *, slots: Sequence[Slot] | None = None,
                        loop: Callable[..., LoopOutcome] | None = None, known: misread.Known | None = None
                        ) -> tuple[tuple[SlotCandidate, ...], LoopOutcome]:
    """The Administration slots from the facts of their fields, asked of the model with the submit tool only (no file
    tool: T85); not asked when no fact is of them (`compound.NOT_ASKED`)."""
    slots = tuple(slots if slots is not None else administration_slots())
    facts = _for(slots, FIELDS, pool)
    saved: list[AdministrationAnswer] = []

    def submit(**arguments: Any) -> str:
        try:
            answer = AdministrationAnswer.model_validate(arguments)
        except ValueError as exc:
            return f"not saved: the answer does not fit the form: {str(exc)[:800]}"
        _, problems = candidates(answer, pool, slots)
        saved[:] = [answer]
        if problems:
            return ("saved, with problems; fix them and submit again (or leave out what cannot be fixed):\n- "
                    + "\n- ".join(problems[:30]))
        return "saved"

    outcome = NOT_ASKED
    if facts:
        tool = Tool("submit_administration", "Submit the Administration slots: {slots: [{slot_id, value, unit, quote, "
                    "file, reason}]}.", AdministrationAnswer.model_json_schema(), submit)
        kw: dict[str, Any] = {"system": _SYSTEM, "user": _task(slots, facts), "tools": [tool]}
        outcome = loop(saved, **kw) if loop else run_tool_loop(model, on_restart=saved.clear, **kw)
    answer = saved[0] if saved else AdministrationAnswer(slots=[])
    return candidates(answer, pool, slots, known)[0], outcome


def run_administration(store: DataRoomStore, model: ChatModel, *, actor: str, facts: Sequence[CheckedFact],
                       inputs: str = "") -> tuple[SlotCandidate, ...]:
    """The Administration agent over the room's frozen facts, its candidates stored as the agent's."""

    def loop(saved: list[BaseModel], **kw: Any) -> LoopOutcome:
        return _loop(store, STAGE, "", model, saved, **kw)

    got, outcome = fill_administration(model, FactPool(facts), loop=loop)
    store_candidates(store, BLOCK, STAGE, PROMPT_VERSION, got, outcome, model, actor=actor, inputs=inputs)
    return got
