"""The Population slot agent (T41; T16 part 4; plan 2026-12-05 slot-first Data room, decisions 1, 3, 4).

Given the Individual block's demographic slots and the data pool, the model reads the files freely and answers through
one submit tool, T14's shape: per slot a value, its unit, the quote it is written in, the file and a plain-English
reason. Code checks each answer and sends problems back to the model; the slots, PK-Sim names and units are the
catalog's (0.5, harvested from the OSP golden files: the Individual's OriginData Species, Population, Age, Weight,
Height and Gender, and a Population's Settings ProportionOfFemales and NumberOfIndividuals). The `indiv.*` family slot
(physiology set by full path) is not this agent's: its paths are harvested from a reference individual, never read here.

Checked in code, never by the model:
- the species is Human (the builder's SubjectSpec; the room models human studies), its quote naming people (subjects,
  volunteers, patients, men, women ...) or the word itself; another species is left to a person;
- the population is one of the harvested human databases (`datasets.HUMAN_POPULATIONS`) and the one the quote's words
  match by the room's own rule (`assemble.population_of`: "Japanese", "Caucasian" ...); a person confirms it;
- the ethnicity is the files' words, found in its quote, and the quote is study-level (T58): a stated population, or a
  demographics summary (counts or percentages by group: the majority, the mix written into the reason, a tie left to a
  person); a quote that is one subject's record (a subject id, a listing row) is refused, and so for the population;
- the sex split, a share of females in %, is what the quote states: a percentage stated beside "female" (or beside
  "male": 100 minus it), counts of men and women in the quote (the share computed by code, its arithmetic in the
  reason), else 0 for words naming men only and 100 for women only; the model's number must agree;
- a mean age, weight or height is stated in its quote in PK-Sim's unit (years, kg, cm; another unit is left to a person,
  never converted), and is not a range's bound or a standard deviation (a value that the quote writes only as "19–45",
  "± 5" or "(SD 5)" is refused);
- the number of subjects is a whole number of at least 1, written in its quote, and not a range's bound;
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
from modeler_agents.slots.compound import Pool, SlotAnswer, SlotCandidate, _checked, per_slot
from modeler_intake.room import find_quote
from modeler_project.dataroom.assemble import _ETHNICITY, population_of, sex_of
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.datasets import HUMAN_POPULATIONS
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

BLOCK = "individual"
STAGE = "slots.individual"
PROMPT_VERSION = "slots-population-1"
SPECIES = "individual.species"
POPULATION = "individual.population"
ETHNICITY = "individual.ethnicity"
FEMALES = "individual.proportion_of_females"
AGE = "individual.age"
WEIGHT = "individual.weight"
HEIGHT = "individual.height"
SUBJECTS = "individual.number_of_subjects"
FAMILY = "individual.parameters"  # physiology by full path: not this agent's
_PEOPLE = re.compile(r"(?i)\b(?:humans?|subjects?|volunteers?|patients?|participants?|individuals?|adults?|children|"
                     r"men|women|males?|females?|persons?|people)\b")
# PK-Sim's own units (OriginData Age year(s), Weight kg, Height cm), as files write them; a value in another unit (months,
# lb, in) is left to a person, never converted here
_UNITS = {
    AGE: re.compile(r"^(?:y|yr|yrs|years?|year\(s\))$", re.IGNORECASE),
    WEIGHT: re.compile(r"^kg$", re.IGNORECASE),
    HEIGHT: re.compile(r"^cm$", re.IGNORECASE),
}
_NUM = r"(\d+(?:[.,]\d+)?)"
# a range ("19–45", "19 to 45") and a spread ("± 5", "+/- 5", "(SD 5)", "mean/SD 68.2/9.1": the 9.1) in the quote: their
# numbers are not a mean
_RANGE = re.compile(rf"{_NUM}\s*(?:-|–|—|to)\s*{_NUM}")
_SPREADS = (re.compile(rf"(?:±|\+/-|\+-)\s*{_NUM}"),
            re.compile(rf"\(\s*S\.?D\.?\s*[:=]?\s*{_NUM}\s*\)", re.IGNORECASE),
            re.compile(rf"\bmean\s*/\s*S\.?D\.?[^\d]*\d+(?:[.,]\d+)?\s*/\s*{_NUM}", re.IGNORECASE))
_FEMALE = r"females?|women|woman"
_MALE = r"males?|men|man"
_SEX = rf"(?:{_FEMALE}|{_MALE})"
_GROUP = r"subjects?|volunteers?|participants?|patients?|individuals?|people|persons?"
# "42% female", "42 % were women", "58% of the subjects were male", "female, 42%", "Female 4 (33.3%)"
_PCT_AFTER = re.compile(rf"{_NUM}\s*%\s*(?:(?:were|was|of|the|all|{_GROUP})\s+){{0,4}}({_SEX})\b", re.IGNORECASE)
_PCT_BEFORE = re.compile(rf"\b({_SEX})\b[\s,:(]*(?:n\s*=\s*)?(?:\d+\s*[,;(]\s*)?{_NUM}\s*%", re.IGNORECASE)
# a head count: "8 men", "8 healthy male volunteers", "22 were women", "men (n = 8)"; the words between the number and
# the sex are adjectives or "were", never a unit or a preposition ("30 years in women", "20 mg in men" are no counts)
_BETWEEN = r"(?:(?!(?:in|of|for|per|with|to|at|on|and|or|years?|y|yrs?|kg|mg|g|cm|ml|mL|h|min|%)\b)[A-Za-z-]+\s+)"
_COUNT_AFTER = re.compile(rf"(?<![\d.,%])(\d+)\s+{_BETWEEN}{{0,2}}?({_SEX})\b", re.IGNORECASE)
_COUNT_BEFORE = re.compile(rf"\b({_SEX})\b\s*\(?\s*n\s*=\s*(\d+)", re.IGNORECASE)
_TOTAL = re.compile(rf"(?<![\d.,%])(\d+)\s+{_BETWEEN}{{0,3}}?(?:{_GROUP})\b", re.IGNORECASE)


class PopulationAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[SlotAnswer]


def population_slots() -> tuple[Slot, ...]:
    """The Individual block's demographic slots, catalog order (the `indiv.*` family slot excepted)."""
    return tuple(s for s in slot_catalog.catalog().slots if s.building_block == BLOCK and s.id != FAMILY)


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


_ID = r"(?:[A-Za-z]{1,3}-?)?\d+"
# a subject's id ("Subject 012", "ID 12", "Subj. S-07") whose digits are not the start of an age range or a count of years
_RECORD = re.compile(rf"(?i)\b(?:subject|subj\.?|volunteer|patient|participant|pt|id)\b\s*(?:no\.?|number|#|id)?\s*[-:#]?\s*{_ID}\b"
                     r"(?!\s*(?:[-–—]\s*\d|to\s+\d|years?\b|yrs?\b|y\b|%|kg\b|cm\b))")
# a listing row: an id cell, then at least two more cells with content
_ROW = re.compile(rf"(?m)^\s*\|?\s*{_ID}\s*\|[^|\n]*\S[^|\n]*\|[^|\n]*\S")
_NUM = r"\d+(?:\.\d+)?"
_GROUP_NAME = re.compile(r"(?i)(?<![a-z])(?P<neg>non[- ]?)?(?P<w>" + "|".join(
    re.escape(w) for w, _ in sorted(_ETHNICITY, key=lambda wd: -len(wd[0]))) + r")(?![a-z])")
_BEFORE = re.compile(rf"(?P<n>{_NUM})\s*(?P<pct>%)?\s*(?:of\s+)?$")
_AFTER = re.compile(rf"\s*[:=]?\s*(?P<n>{_NUM})\s*(?:(?P<pct>%)|\(\s*(?P<p>{_NUM})\s*%\s*\))?")


def _record_problem(where: str, quote: str) -> str | None:
    """One subject's line (a subject id, a listing row) says nothing about the study's ethnicity (T58)."""
    if _RECORD.search(quote) or _ROW.search(quote):
        return (f"{where}: the quote is one subject's record, not the study's: quote the stated population or the "
                "demographics summary (counts or percentages by group), or give null")
    return None


def _groups(quote: str) -> tuple[list[tuple[str, float | None, float | None]], bool]:
    """The ethnicity groups a demographics summary names, each with its (count, percent), and whether the quote
    names two or more groups at all: "White 18 (75 %), Asian 6 (25 %)", "20 White and 4 Asian", "75 % White, 25 % Asian"."""
    found: dict[str, tuple[float | None, float | None]] = {}
    for m in _GROUP_NAME.finditer(quote):
        name = ("non-" if m.group("neg") else "") + m.group("w").casefold()
        count = pct = None
        if before := _BEFORE.search(quote[:m.start()]):
            n = float(before.group("n"))
            count, pct = (None, n) if before.group("pct") else (n, None)
        elif after := _AFTER.match(quote[m.end():]):
            n = float(after.group("n"))
            count, pct = ((None, n) if after.group("pct") else (n, float(after.group("p")) if after.group("p") else None))
        found.setdefault(name, (count, pct))
    return [(g, c, p) for g, (c, p) in found.items()], len(found) >= 2


def _majority(where: str, value: str, quote: str, reason: str) -> tuple[str | None, str | None]:
    """(reason with the mix stated, problem): the value must be the majority group of a demographics summary; a mix
    that cannot be read, a tie or a negated group is left to a person."""
    groups, mixed = _groups(quote)
    if not mixed:
        return reason, None
    use_pct = all(p is not None for _, _, p in groups)
    if not use_pct and not all(c is not None for _, c, _ in groups):
        return None, f"{where}: the quote names several groups but not a number for each: give null; a person decides"
    scored = [(g, p if use_pct else c) for g, c, p in groups]
    top = max(n for _, n in scored)  # type: ignore[type-var]
    leaders = [g for g, n in scored if n == top]
    mix = ", ".join(" ".join(x for x in (g, None if c is None else f"{c:g}", None if q is None else f"({q:g} %)") if x)
                    for g, c, q in groups)
    if len(leaders) > 1 or leaders[0].startswith("non-"):
        return None, f"{where}: the quote's groups have no single majority group ({mix}): give null; a person decides"
    if value.casefold() != leaders[0]:
        return None, f"{where}: the quote's majority is {leaders[0]} ({mix}), not {value}: give the majority and state the mix"
    return f"{reason} (mix in the quote: {mix}; majority {leaders[0]})".strip(), None


def _word(answer: SlotAnswer, pool: Pool) -> tuple[SlotCandidate | None, list[str]]:
    """Species, population database or ethnicity: a word, checked against its quote."""
    where = answer.slot_id
    value = str(answer.value).strip()
    if not value or misread.number(answer.value) is not None:
        return None, [f"{where}: give a word, not a number"]
    found, why = _found(answer, pool)
    if why:
        return None, [why]
    quote = answer.quote
    if where in (POPULATION, ETHNICITY) and (why := _record_problem(where, quote)):
        return None, [why]
    if where == SPECIES:
        if value.casefold() != "human":
            return None, [f"{where}: only Human studies are modelled here; another species ({value}) is a person's call"]
        if not _PEOPLE.search(quote):
            return None, [f"{where}: the quote names no people (subjects, volunteers, patients ...): quote those words"]
        return _candidate(answer, found, "Human"), []  # type: ignore[arg-type]
    if where == POPULATION:
        if value not in HUMAN_POPULATIONS:
            return None, [(f"{where}: give one of PK-Sim's human population databases ({', '.join(HUMAN_POPULATIONS)}), "
                           f"not {value!r}")]
        said = population_of(quote)
        if said is None:
            return None, [f"{where}: the quote names no ethnicity a database matches: quote those words, or give null"]
        if said != value:
            return None, [f"{where}: the quote's words match {said}, not {value}"]
        return _candidate(answer, found, value, f"{answer.reason} (the database the quote's words match: a person "  # type: ignore[arg-type]
                          "confirms it)"), []
    if not re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", quote, re.IGNORECASE):
        return None, [f"{where}: the quote does not say {value!r}: give the ethnicity in the file's words"]
    reason, why = _majority(where, value, quote, answer.reason)
    if why:
        return None, [why]
    return _candidate(answer, found, value, reason or ""), []  # type: ignore[arg-type]


def _is_female(word: str) -> bool:
    return re.fullmatch(_FEMALE, word, re.IGNORECASE) is not None


def _stated_shares(quote: str) -> tuple[set[float], str]:
    """The shares of females (%) the quote's words state, and how: a percentage by a sex, counts of men and women (or
    one sex's count and the total), or one sex named with no number by it ("58% were male" is a percentage, not men
    only; "Of 40 subjects, 22 were women" is 55 %)."""
    shares: set[float] = set()
    for m in _PCT_AFTER.finditer(quote):
        pct = float(m.group(1).replace(",", "."))
        shares.add(pct if _is_female(m.group(2)) else 100.0 - pct)
    for m in _PCT_BEFORE.finditer(quote):
        pct = float(m.group(2).replace(",", "."))
        shares.add(pct if _is_female(m.group(1)) else 100.0 - pct)
    if shares:
        return shares, "a percentage the quote states"
    counts: dict[bool, set[int]] = {True: set(), False: set()}
    for m in _COUNT_AFTER.finditer(quote):
        counts[_is_female(m.group(2))].add(int(m.group(1)))
    for m in _COUNT_BEFORE.finditer(quote):
        counts[_is_female(m.group(1))].add(int(m.group(2)))
    totals = {int(m.group(1)) for m in _TOTAL.finditer(quote)}
    if len(counts[True]) == 1 and len(counts[False]) == 1:
        (f,), (m_,) = counts[True], counts[False]
        n = f + m_
    elif len(counts[True]) + len(counts[False]) == 1 and len(totals) == 1:
        (n,) = totals
        ((female, (k,)),) = ((sex, c) for sex, c in counts.items() if c)
        if k > n:
            return set(), ""
        f = k if female else n - k
    elif counts[True] or counts[False]:
        return set(), ""  # a count by a sex, and no way to the share: never "men only"
    else:
        sex = sex_of(quote)
        if sex == "MALE":
            return {0.0}, "the quote names men only"
        if sex == "FEMALE":
            return {100.0}, "the quote names women only"
        return set(), ""
    if n <= 0:
        return set(), ""
    share = round(100.0 * f / n, 1)
    return {share}, f"{f} women of {n} subjects: 100 × {f} / {n} = {share:g} %"


def _females(answer: SlotAnswer, pool: Pool) -> tuple[SlotCandidate | None, list[str]]:
    where = answer.slot_id
    value = misread.number(answer.value)
    if value is None or not math.isfinite(value) or not 0 <= value <= 100:
        return None, [f"{where}: give the share of females as a number from 0 to 100 (%)"]
    found, why = _found(answer, pool)
    if why:
        return None, [why]
    shares, how = _stated_shares(answer.quote)
    if not shares:
        return None, [(f"{where}: the quote states no sex split (men or women only, a percentage by a sex, or counts of "
                       "men and women): quote those words")]
    if not any(abs(value - s) <= 0.5 for s in shares):
        shown = ", ".join(f"{s:g}" for s in sorted(shares))
        return None, [f"{where}: the quote states {shown} % females ({how}), not {misread.shown(value)}"]
    near = min(shares, key=lambda s: abs(value - s))
    return _candidate(answer.model_copy(update={"unit": "%"}), found, near, f"{answer.reason} ({how})"), []  # type: ignore[arg-type]


def _masked(quote: str) -> str:
    """The quote without its ranges' and spreads' numbers: what is left states a mean (or a median)."""
    out = _RANGE.sub(" ", quote)
    for pattern in _SPREADS:
        out = pattern.sub(lambda m: m.group(0)[:m.start(1) - m.start(0)] + " " + m.group(0)[m.end(1) - m.start(0):], out)
    return out


def _numeric(answer: SlotAnswer, slot: Slot, pool: Pool) -> tuple[SlotCandidate | None, list[str]]:
    """A mean age, weight or height, or the number of subjects: T14's checks, with what only these slots need."""
    where = slot.id
    value = misread.number(answer.value)
    if value is None or not math.isfinite(value):
        return None, [f"{where}: give the value as a number"]
    answer = answer.model_copy(update={"value": value})
    if slot.id == SUBJECTS:
        if value < 1 or value != int(value):
            return None, [f"{where}: the number of subjects is a whole number of at least 1, not {misread.shown(value)}"]
    elif not _UNITS[slot.id].match(answer.unit.strip()):
        return None, [(f"{where}: give the unit as the file writes it ({slot.label.rsplit('(', 1)[-1].rstrip(')')} or "
                       f"another of its kind), not {answer.unit!r}")]
    c, problems = _checked(answer, slot, pool)
    if c is None:
        return None, problems
    if not misread.stated_in(value, _masked(answer.quote)):
        return None, [(f"{where}: the quote writes {misread.shown(value)} only as a range's bound or a standard "
                       "deviation: give the mean (or median) it states, or null")]
    return c, []


def candidates(answer: PopulationAnswer, pool: Pool, slots: Sequence[Slot] | None = None,
               known: misread.Known | None = None) -> tuple[tuple[SlotCandidate, ...], list[str]]:
    """Code's reading of the model's answer: the slots' candidates (checked, misreadings refused), and a candidate with
    no value, saying why, for each slot left without one (decision 3)."""
    slots = tuple(slots if slots is not None else population_slots())
    by_id = {s.id: s for s in slots}
    checked: list[SlotCandidate] = []
    problems: list[str] = []
    refused: dict[str, list[str]] = {}
    for a in answer.slots:
        slot = by_id.get(a.slot_id)
        if a.slot_id == FAMILY:
            c, why = None, [f"{FAMILY}: physiology by path is set from a reference individual, not read here; leave it out"]
        elif slot is None:
            c, why = None, [f"{a.slot_id}: no such slot; the slots are listed in the task"]
        elif a.value is None:
            c, why = SlotCandidate(slot_id=slot.id, value=None, reason=a.reason or "not given in the pool"), []
        elif slot.id in (SPECIES, POPULATION, ETHNICITY):
            c, why = _word(a, pool)
        elif slot.id == FEMALES:
            c, why = _females(a, pool)
        else:
            c, why = _numeric(a, slot, pool)
        problems += why
        refused.setdefault(a.slot_id, []).extend(w.split(": ", 1)[-1] for w in why)
        if c is not None:
            checked.append(c)
    return per_slot(slots, checked, refused, known), problems


_SYSTEM = """You fill the Individual / population building block of a PBPK model (PK-Sim) from a client's files: who
the study's subjects were.
You are given the slots and the files. Read the files with the tools, then submit once with submit_population, one
entry per slot: the value, its unit as the file writes it, the quote (the file's words, copied exactly) and the file,
and a short plain-English reason. A slot the files do not give: value null, and say so in the reason. Never fill a slot
from what is usual: give only what the file states. Two studies or two values for one slot: submit both.
- species: Human for human subjects. population: one of the PK-Sim databases listed, only when the quote names the
  subjects' ethnicity; ethnicity: the file's own words, from the study's stated population or
  demographics summary (the majority when it gives a mix; say the mix in the reason), never one subject's line.
- sex split: the share of females in % (0 men only, 100 women only), from the quote's words, percentages or counts.
- age, weight, height: the mean (or median) as stated, in years, kg and cm (another unit: null, say so in the reason);
  never a range's bound or a standard deviation.
- number of subjects: as the file states it."""


def _task(slots: Sequence[Slot], pool: Pool) -> str:
    lines = ["Slots:"]
    for s in slots:
        lines.append(f"- {s.id}: {s.label}")
    lines.append("Population databases: " + ", ".join(HUMAN_POPULATIONS))
    lines.append("\nFiles in the pool: " + ", ".join(pool) if pool else "\nThe pool has no readable file.")
    return "\n".join(lines)


def fill_population(model: ChatModel, pool: Pool, *, slots: Sequence[Slot] | None = None,
                    loop: Callable[..., LoopOutcome] | None = None, known: misread.Known | None = None
                    ) -> tuple[tuple[SlotCandidate, ...], LoopOutcome]:
    """Ask the model for the demographic slots from the pool; the candidates are code's reading of its last answer."""
    slots = tuple(slots if slots is not None else population_slots())
    saved: list[PopulationAnswer] = []

    def submit(**arguments: Any) -> str:
        try:
            answer = PopulationAnswer.model_validate(arguments)
        except ValueError as exc:
            return f"not saved: the answer does not fit the form: {str(exc)[:800]}"
        _, problems = candidates(answer, pool, slots)
        saved[:] = [answer]
        if problems:
            return ("saved, with problems; fix them and submit again (or leave out what cannot be fixed):\n- "
                    + "\n- ".join(problems[:30]))
        return "saved"

    tool = Tool("submit_population", "Submit the Individual / population slots: {slots: [{slot_id, value, unit, quote, "
                "file, reason}]}.", PopulationAnswer.model_json_schema(), submit)
    kw: dict[str, Any] = {"system": _SYSTEM, "user": _task(slots, pool), "tools": [*_doc_tools(dict(pool)), tool]}
    outcome = loop(saved, **kw) if loop else run_tool_loop(model, on_restart=saved.clear, **kw)
    answer = saved[0] if saved else PopulationAnswer(slots=[])
    return candidates(answer, pool, slots, known)[0], outcome


def run_population(store: DataRoomStore, model: ChatModel, *, actor: str, pool: Pool | None = None,
                   inputs: str = "") -> tuple[SlotCandidate, ...]:
    """The Population agent over the room's pool, its candidates stored as the agent's."""
    pool = _used_files(store) if pool is None else pool

    def loop(saved: list[BaseModel], **kw: Any) -> LoopOutcome:
        return _loop(store, STAGE, "", model, saved, **kw)

    got, outcome = fill_population(model, pool, loop=loop)
    who = outcome.answered_by or getattr(model, "label", "") or f"{model.provider}/{model.model}"
    ident = outcome.answered_on or f"{model.provider}/{model.model}"
    store.put_slot_candidates(BLOCK, [c.model_dump(mode="json") for c in got],
                              agent={"model": ident, "label": who, "prompt": PROMPT_VERSION, "by": actor,
                                     "inputs": inputs if outcome.status != "LLM_UNAVAILABLE" else ""})
    store.record_author(stage=STAGE, file="", model=who, identity=ident, prompt=PROMPT_VERSION)
    return got
