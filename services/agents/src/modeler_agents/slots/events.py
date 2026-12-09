"""The Events slot agent (T40; T16 part 3; plan 2026-12-05 slot-first Data room, decisions 1, 3, 4).

Given the Events building block's slots and the data pool, the model reads the files freely and answers through one
submit tool, T14's shape: per slot a value, its unit, the quote it is written in, the file and a plain-English reason.
Code checks each answer and sends problems back to the model; the slots, PK-Sim names and units are the catalog's (0.4,
harvested from the OSP golden files: a meal event's Template and StartTime; a co-administered compound with its own
protocol's InputDose and Start time).

Checked in code, never by the model:
- no event is invented: a meal's quote names a meal (a quote that states only fasting, or food withheld, is no meal);
  a co-administered drug's quote names that drug, and it is not the drug modelled (the brief's name); a meal time with
  no meal, or a co-administered dose or time with no co-administered drug, is refused, and so is a co-administered
  dose or time whose quote names none of the drugs, or a dose whose amount sits by the drug modelled (its own dose);
- the meal kind is one of PK-Sim's meal templates harvested (high-fat breakfast, standard): high-fat only when the
  quote says it, standard only when it does not;
- a time is relative to the dose, negative before it, its number stated in its quote with a time unit ("with a meal"
  states 0, only when the quote states no other time or order); where the quote's words tie the event to the dose
  ("given 30 min after the start of a breakfast", "breakfast 1 h before dosing", "lunch 4 h post-dose"), the sign must
  agree with them; where they do not, the value is kept and flagged for a person to check the sign;
- the co-administered dose is a mass (or mass per kg), its number stated in its quote with a mass unit;
- the misreadings `misread` names (an exponent lost, a test condition read as the value, one value twice) as T14/T16.
Output: candidates stored in the Data room (`DataRoomStore.put_slot_candidates`); nothing here writes the CPF.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from modeler_agents.dataroom.stages import _doc_tools, _loop, _used_files
from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_agents.slots import misread
from modeler_agents.slots.administration import _TIME_UNIT
from modeler_agents.slots.compound import Pool, SlotAnswer, SlotCandidate, _checked, model_values, per_slot
from modeler_intake.room import find_quote
from modeler_project.dataroom.slot_review import compound_name
from modeler_project.dataroom.store import DataRoomStore
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

BLOCK = "events"
STAGE = "slots.events"
PROMPT_VERSION = "slots-events-1"
MEAL_KIND = "events.meal_kind"
MEAL_TIME = "events.meal_time"
DRUG = "events.coadministered_drug"
CO_DOSE = "events.coadministered_dose"
CO_TIME = "events.coadministered_time"
# the catalog's meal kinds: PK-Sim's meal templates "Meal: High-fat breakfast (Human)" and "Meal: Standard (Human)"
KINDS = ("high_fat_breakfast", "standard")
_MEAL_NOUN = r"breakfast|meals?|lunch|dinner|supper|snack"
_MEAL = re.compile(rf"(?i)\b(?:{_MEAL_NOUN}|food|fed)\b")
_NAMED_MEAL = re.compile(rf"(?i)\b(?:{_MEAL_NOUN})\b")
_NO_MEAL = re.compile(r"(?i)\bfast(?:ed|ing)?\b|\bwithheld\b|\bwithout\s+food\b|\bno\s+food\b|\bempty\s+stomach\b")
_HIGH_FAT = re.compile(r"(?i)\bhigh[- ](?:fat|calorie)\b")
_MASS = re.compile(r"^(?:µg|μg|ug|mcg|mg|g)(?:\s*/\s*kg)?$", re.IGNORECASE)
_DOSE_WORDS = re.compile(r"(?i)\b(?:dos(?:e|es|ed|ing)|administration)\b")
# the sentence's subject is the dose: "<drug> was given/administered/dosed ... T after <event>"
_GIVEN = re.compile(r"(?i)\b(?:given|administered|dosed)\b")
# "T before|after X": X's words up to the first punctuation say what the subject is placed against
_ORDER = re.compile(r"(?i)\b(before|prior\s+to|after|following)\s+([^,;.()]{1,60})")
_ADJECTIVE = re.compile(r"(?i)\b(?:the|a|an)\s+$")  # "the following breakfast": no order
_PRE_POST = re.compile(r"(?i)\b(pre|post)[- ]?dos(?:e|ing)\b")
# a number as a time or a mass in the quote's own words ("30 min", "30-min", "200 mg", "0.5 mg/kg")
_TIME_AMOUNT = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*-?\s*(?:s|sec|seconds?|min|mins|minutes?|h|hr|hrs|hours?|d|days?"
                          r"|weeks?)(?![A-Za-z])", re.IGNORECASE)
_MASS_AMOUNT = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(?:µg|μg|ug|mcg|mg|g)(?:\s*/\s*kg)?(?![A-Za-z])", re.IGNORECASE)
# the words that state a meal at the dose: 0 ("with a standard breakfast", "with food")
_WITH_MEAL = re.compile(rf"(?i)\bwith\s+(?:[\w-]+\s+){{0,3}}(?:{_MEAL_NOUN}|food)\b")
_TOGETHER = r"\btogether\b|\bsimultaneous(?:ly)?\b|\bsame\s+time\b"

class EventsAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[SlotAnswer]


def events_slots() -> tuple[Slot, ...]:
    """The Events block's slots, in the catalog's order."""
    return tuple(s for s in slot_catalog.catalog().slots if s.building_block == BLOCK)


def _found(answer: SlotAnswer, pool: Pool) -> tuple[tuple[str, int | None] | None, str | None]:
    where = answer.slot_id
    if answer.file not in pool:
        return None, f"{where}: no file {answer.file!r} in the pool"
    found = find_quote(pool[answer.file][1], answer.quote)
    if found is None:
        return None, f"{where}: the quote is not in {answer.file}; copy the file's words exactly"
    return found, None


def _candidate(answer: SlotAnswer, found: tuple[str, int | None], value: Any, reason: str = "") -> SlotCandidate:
    part, line = found
    return SlotCandidate(slot_id=answer.slot_id, value=value, unit=answer.unit.strip(), quote=answer.quote.strip(),
                         file=answer.file, page=part, line=line, reason=reason or answer.reason)


def _no_meal(quote: str) -> bool:
    """The quote states fasting or food withheld and names no meal."""
    return bool(_NO_MEAL.search(quote)) and not _NAMED_MEAL.search(quote)


def _kind(answer: SlotAnswer, pool: Pool) -> tuple[SlotCandidate | None, list[str]]:
    where = answer.slot_id
    value = str(answer.value).strip().lower()
    if value not in KINDS:
        return None, [f"{where}: give one of {', '.join(KINDS)} (PK-Sim's meal templates), not {answer.value!r}"]
    found, why = _found(answer, pool)
    if why:
        return None, [why]
    if _no_meal(answer.quote) or not _MEAL.search(answer.quote):
        said = "states no meal (fasting or food withheld)" if _no_meal(answer.quote) else "names no meal"
        return None, [f"{where}: the quote {said}: quote the words that say a meal was given, or give null"]
    high = bool(_HIGH_FAT.search(answer.quote))
    if value == "high_fat_breakfast" and not high:
        return None, [f"{where}: the quote does not say high-fat: give standard, or quote the words that say it"]
    if value == "standard" and high:
        return None, [f"{where}: the quote says high-fat: give high_fat_breakfast"]
    return _candidate(answer, found, value), []  # type: ignore[arg-type]


def _words(*names: str) -> re.Pattern[str] | None:
    """The names as whole words, any case; None for no name."""
    names = tuple(n for n in names if n)
    return re.compile("|".join(r"(?<!\w)" + re.escape(n) + r"(?!\w)" for n in names), re.IGNORECASE) if names else None


def _drug(answer: SlotAnswer, pool: Pool, modelled: str) -> tuple[SlotCandidate | None, list[str]]:
    where = answer.slot_id
    name = str(answer.value).strip()
    if not name or misread.number(answer.value) is not None:
        return None, [f"{where}: give the co-administered drug's name as the file writes it"]
    if modelled and name.casefold() == modelled.strip().casefold():
        return None, [f"{where}: {name} is the drug modelled, not a co-administered one"]
    found, why = _found(answer, pool)
    if why:
        return None, [why]
    if not _words(name).search(answer.quote):  # type: ignore[union-attr]
        return None, [f"{where}: the quote does not name {name!r}: quote the words that say it was given"]
    return _candidate(answer, found, name), []  # type: ignore[arg-type]


def _order(quote: str, event: re.Pattern[str], modelled: re.Pattern[str] | None) -> set[int]:
    """The signs the quote's words give the event's time relative to the dose: +1 after the dose, -1 before it. Only a
    phrase that ties the event to the dose counts:
    - "<the dose> ... T before|after <event>" (the subject given, administered or dosed, or the drug modelled, and not
      the event): the event after (+1) or before (-1) the dose;
    - "<event> ... T before|after <the dose or the drug modelled>": the event before (-1) or after (+1) it;
    - "pre-dose" -1, "post-dose" +1, in a sentence that names the event.
    Anything else ("lunch 4 h after breakfast", "the following breakfast", "after an overnight fast") gives no sign."""
    signs: set[int] = set()
    sentences = [x for x in re.split(r"(?<=[.;])\s+", quote) if x.strip()]
    for sentence in sentences:
        for m in _ORDER.finditer(sentence):
            subject = sentence[:m.start()]
            if m.group(1).lower() == "following" and _ADJECTIVE.search(subject):
                continue
            before = m.group(1).lower().startswith(("before", "prior"))
            against = m.group(2)
            dose_against = bool(_DOSE_WORDS.search(against) or (modelled and modelled.search(against)))
            if event.search(against) and not event.search(subject) \
                    and (_GIVEN.search(subject) or _DOSE_WORDS.search(subject) or (modelled and modelled.search(subject))):
                signs.add(1 if before else -1)
            elif dose_against and not event.search(against) and event.search(subject):
                signs.add(-1 if before else 1)
        if event.search(sentence):
            signs |= {-1 if p.group(1).lower() == "pre" else 1 for p in _PRE_POST.finditer(sentence)}
    return signs


def _amount_at(value: float, quote: str, amounts: re.Pattern[str]) -> int | None:
    """Where the quote states the value with its unit (a time, a mass), or None."""
    for m in amounts.finditer(quote):
        got = misread.number(m.group(1).replace(",", "."))
        if got is not None and abs(got - value) <= misread.SAME * max(abs(value), 1e-12):
            return m.start()
    return None


def _time(answer: SlotAnswer, slot: Slot, pool: Pool, event: re.Pattern[str] | None, what: str,
          modelled: re.Pattern[str] | None) -> tuple[SlotCandidate | None, list[str]]:
    """A time relative to the dose: stated in its quote with a time unit, its sign agreeing with the quote's words."""
    where = slot.id
    value = misread.number(answer.value)
    if value is None or not math.isfinite(value):
        return None, [f"{where}: give the time as a number"]
    if not _TIME_UNIT.match(answer.unit.strip()):
        return None, [f"{where}: give the time's unit as the file writes it (min, h, ...), not {answer.unit!r}"]
    found, why = _found(answer, pool)
    if why:
        return None, [why]
    if event is None and (_no_meal(answer.quote) or not _MEAL.search(answer.quote)):  # a meal's time names the meal
        return None, [f"{where}: the quote names no meal: quote the words that place the meal"]
    anchor = event if event is not None else _MEAL
    signs = _order(answer.quote, anchor, modelled)
    if value == 0:
        at_dose = _WITH_MEAL.search(answer.quote) if event is None else re.search(
            _TOGETHER + r"|\bwith\s+(?:[\w-]+\s+){0,3}(?:" + event.pattern + ")", answer.quote, re.IGNORECASE)
        if not at_dose:
            return None, [f"{where}: the quote does not say the {what} was at the dose: quote the words for 0"]
        if signs or _TIME_AMOUNT.search(answer.quote):
            return None, [(f"{where}: the quote also states a time or an order: give that time, or quote only the "
                           "words that put it at the dose")]
        return _candidate(answer, found, 0.0, f"{answer.reason} (the words state 0: at the dose)"), []  # type: ignore[arg-type]
    c, problems = _checked(answer.model_copy(update={"value": abs(value)}), slot, pool)
    if c is None:
        return None, problems
    if _amount_at(abs(value), answer.quote, _TIME_AMOUNT) is None:
        return None, [f"{where}: the quote does not state {misread.shown(abs(value))} as a time (with its unit)"]
    sign = 1 if value > 0 else -1
    where_said = {1: "after the dose", -1: "before the dose"}
    if len(signs) == 1 and sign not in signs:
        (said,) = signs
        return None, [(f"{where}: the quote places the {what} {where_said[said]}: give "
                       f"{misread.shown(said * abs(value))} (negative before the dose)")]
    note = (f"{where_said[sign]}, as the quote's words say" if signs == {sign}
            else "the sign is the agent's reading: check the sign against the quote")
    return c.model_copy(update={"value": value, "reason": f"{answer.reason} ({note})"}), []


def _co_dose(c: SlotCandidate, drugs: re.Pattern[str] | None, modelled: re.Pattern[str] | None) -> str | None:
    """Why a co-administered dose is refused: no co-administered drug, its quote names none, or its amount sits by the
    drug modelled (that drug's own dose)."""
    if drugs is None:
        return "a dose with no co-administered drug: give the drug with its quote"
    if not drugs.search(c.quote):
        return "the quote does not name the co-administered drug: it may be the modelled drug's dose"
    at = _amount_at(float(c.value), c.quote, _MASS_AMOUNT)  # type: ignore[arg-type]
    if at is None:
        return f"the quote does not state {misread.shown(c.value)} as a dose (with a mass unit)"  # type: ignore[arg-type]
    if modelled is not None:
        def distance(m: re.Match[str]) -> int:
            return min(abs(m.start() - at), abs(m.end() - at))
        mine = min((distance(m) for m in drugs.finditer(c.quote)), default=None)
        theirs = min((distance(m) for m in modelled.finditer(c.quote)), default=None)
        if theirs is not None and (mine is None or theirs < mine):
            return "the amount sits by the drug modelled: it is that drug's dose, not the co-administered drug's"
    return None


def candidates(answer: EventsAnswer, pool: Pool, slots: Sequence[Slot] | None = None,
               known: misread.Known | None = None, modelled: str = "") -> tuple[tuple[SlotCandidate, ...], list[str]]:
    """Code's reading of the model's answer: the slots' candidates (checked, misreadings refused, no event invented),
    and a candidate with no value, saying why, for each slot left without one (decision 3). `modelled` is the drug
    being modelled (the brief's), never a co-administered one; it also anchors the order of the quote's words."""
    slots = tuple(slots if slots is not None else events_slots())
    by_id = {s.id: s for s in slots}
    me = _words(modelled.strip())
    problems: list[str] = []
    refused: dict[str, list[str]] = {}

    def refuse(slot_id: str, why: list[str]) -> None:
        problems.extend(why)
        refused.setdefault(slot_id, []).extend(w.split(": ", 1)[-1] for w in why)

    checked: list[SlotCandidate] = []
    for a in answer.slots:
        slot = by_id.get(a.slot_id)
        if slot is None:
            c, why = None, [f"{a.slot_id}: no such slot; the slots are listed in the task"]
        elif a.value is None:
            c, why = SlotCandidate(slot_id=slot.id, value=None, reason=a.reason or "not given in the pool"), []
        elif slot.id == MEAL_KIND:
            c, why = _kind(a, pool)
        elif slot.id == DRUG:
            c, why = _drug(a, pool, modelled)
        elif slot.id in (MEAL_TIME, CO_TIME):
            c, why = None, []  # after the meals and the drugs: a time needs its event
        else:
            c, why = _checked(a, slot, pool)
            if c is not None and not _MASS.match(a.unit.strip()):
                c, why = None, [f"{slot.id}: give the dose's unit as the file writes it (mg, mg/kg, ...), not {a.unit!r}"]
        refuse(a.slot_id, why)
        if c is not None:
            checked.append(c)
    meals = any(c.slot_id == MEAL_KIND and c.value is not None for c in checked)
    drugs = _words(*sorted({str(c.value) for c in checked if c.slot_id == DRUG and c.value is not None}))
    for a in answer.slots:
        if a.slot_id not in (MEAL_TIME, CO_TIME) or a.value is None or a.slot_id not in by_id:
            continue
        if a.slot_id == MEAL_TIME:
            c, why = _time(a, by_id[MEAL_TIME], pool, None, "meal", me)
            if c is not None and not meals:
                c, why = None, [f"{MEAL_TIME}: a meal time with no meal: give the meal's kind with its quote, or null"]
        elif drugs is None:
            c, why = None, [f"{CO_TIME}: a start time with no co-administered drug: give the drug with its quote"]
        elif not drugs.search(a.quote):
            c, why = None, [f"{CO_TIME}: the quote does not name the co-administered drug"]
        else:
            c, why = _time(a, by_id[CO_TIME], pool, drugs, "co-administered drug", me)
        refuse(a.slot_id, why)
        if c is not None:
            checked.append(c)
    kept: list[SlotCandidate] = []
    for c in checked:
        if c.slot_id == CO_DOSE and c.value is not None and (why_not := _co_dose(c, drugs, me)):
            refuse(CO_DOSE, [f"{CO_DOSE}: {why_not}"])
            continue
        kept.append(c)
    return per_slot(slots, kept, refused, known), problems


_SYSTEM = """You fill the Events building block of a PBPK model (PK-Sim) from a client's files: a meal given around
the dose, and another drug given in the same study (co-administration, e.g. a DDI perpetrator).
You are given the slots and the files. Read the files with the tools, then submit once with submit_events, one entry per
slot: the value, its unit as the file writes it, the quote (the file's words, copied exactly) and the file, and a short
plain-English reason. A slot the files do not give: value null, and say so in the reason. Never invent an event: fasted
dosing, or files silent on food or other drugs, means null; the drug modelled is never a co-administered one. Two studies or two values for one slot: submit both.
- meal kind: high_fat_breakfast (the quote says high-fat) or standard (any other meal).
- meal time and the co-administered drug's start: relative to the dose of the drug being modelled, negative before the
  dose, in the unit as stated ("dosed 30 min after the start of breakfast" is -30 min; "with a meal" is 0).
- co-administered drug: its name as written; its dose as stated, with its unit. Never compute a value: give what the
  file states."""


def _task(slots: Sequence[Slot], pool: Pool) -> str:
    lines = ["Slots:"]
    for s in slots:
        lines.append(f"- {s.id}: {s.label}" + (f" [{s.unit}]" if s.unit else ""))
    lines.append("\nFiles in the pool: " + ", ".join(pool) if pool else "\nThe pool has no readable file.")
    return "\n".join(lines)


def fill_events(model: ChatModel, pool: Pool, *, slots: Sequence[Slot] | None = None,
                loop: Callable[..., LoopOutcome] | None = None, known: misread.Known | None = None, modelled: str = ""
                ) -> tuple[tuple[SlotCandidate, ...], LoopOutcome]:
    """Ask the model for the Events slots from the pool; the candidates are code's reading of its last answer.
    `modelled` is the drug being modelled (the brief's name), told to the model and checked in code."""
    slots = tuple(slots if slots is not None else events_slots())
    saved: list[EventsAnswer] = []

    def submit(**arguments: Any) -> str:
        try:
            answer = EventsAnswer.model_validate(arguments)
        except ValueError as exc:
            return f"not saved: the answer does not fit the form: {str(exc)[:800]}"
        _, problems = candidates(answer, pool, slots, modelled=modelled)
        saved[:] = [answer]
        if problems:
            return ("saved, with problems; fix them and submit again (or leave out what cannot be fixed):\n- "
                    + "\n- ".join(problems[:30]))
        return "saved"

    tool = Tool("submit_events", "Submit the Events slots: {slots: [{slot_id, value, unit, quote, file, reason}]}.",
                EventsAnswer.model_json_schema(), submit)
    user = _task(slots, pool) + (f"\nThe drug modelled: {modelled}." if modelled else "")
    kw: dict[str, Any] = {"system": _SYSTEM, "user": user, "tools": [*_doc_tools(dict(pool)), tool]}
    outcome = loop(saved, **kw) if loop else run_tool_loop(model, on_restart=saved.clear, **kw)
    answer = saved[0] if saved else EventsAnswer(slots=[])
    return candidates(answer, pool, slots, known, modelled)[0], outcome


def run_events(store: DataRoomStore, model: ChatModel, *, actor: str, pool: Pool | None = None,
               inputs: str = "") -> tuple[SlotCandidate, ...]:
    """The Events agent over the room's pool, its candidates stored as the agent's."""
    pool = _used_files(store) if pool is None else pool

    def loop(saved: list[BaseModel], **kw: Any) -> LoopOutcome:
        return _loop(store, STAGE, "", model, saved, **kw)

    got, outcome = fill_events(model, pool, loop=loop, known=model_values(store), modelled=compound_name(store))
    who = outcome.answered_by or getattr(model, "label", "") or f"{model.provider}/{model.model}"
    ident = outcome.answered_on or f"{model.provider}/{model.model}"
    store.put_slot_candidates(BLOCK, [c.model_dump(mode="json") for c in got],
                              agent={"model": ident, "label": who, "prompt": PROMPT_VERSION, "by": actor,
                                     "inputs": inputs if outcome.status != "LLM_UNAVAILABLE" else ""})
    store.record_author(stage=STAGE, file="", model=who, identity=ident, prompt=PROMPT_VERSION)
    return got
