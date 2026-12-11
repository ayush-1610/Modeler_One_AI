"""The Compound slot agent (T14; plan 2026-12-05 slot-first Data room, decisions 1, 4, 5; T85 one fact store).

Given the Compound building block's slots (and every other salt-sensitive one: the dose) and the facts the room's frozen
reading holds (`slots.stage.slot_facts`: the same checked facts the room's dose card, clinical sets and send read; spec
2026-12-10 §5.6), it proposes per slot a value, its unit, the quote it is written in, the file, and a plain-English
reason. It never reads a raw file (T85: G4, the T66 run had 389.93 mg in the slots and no salt in the room's reading).

- **Code's slots.** The molecular weight and the dose are worked out by code from the facts, by the rule the room's dose
  card uses (decision 5: the salt factor applies to MW and dose; PK-Sim models the free base):
  - each stated molecular weight's form is the card's reading (`dosecard.mw_forms`); a salt's becomes the free base's:
    the base the facts state beside it (its pair), else MW(salt) minus its counterions (`code_readers.base_mw`, T14's
    rule), else no value, said;
  - each dose is the dose card's on the same facts (`dosecard.dose_card`): dose × MW(base) / MW(salt) through
    `identity.to_base`, the one place the salt rule is written. What the card cannot work out (a counterion not listed,
    a molecular weight missing, two of one form) is the slot's reason, the value left out, never guessed.
- **The model's slots.** The other slots with a checklist field (`FIELDS`) are asked of the model over those facts only:
  it is given the facts with their files and quotes and one submit tool, no file tool. Code checks each answer (the slot
  exists, the quote is a fact's of that file, the value in the quote, the misreadings `misread` names) and sends problems
  back. A slot no checklist item reads (`FIELDS` has none: computed, a PK-Sim default, fitted) is said so, not asked.
The output is a slot candidate stored in the Data room (`DataRoomStore.put_slot_candidates`); nothing here writes the
CPF.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_agents.dataroom.stages import _loop
from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_agents.slots import misread
from modeler_intake.room import find_quote, unmarked
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.administration import dose_unit
from modeler_project.dataroom.code_readers import base_mw
from modeler_project.dataroom.dosecard import (
    EQUIVALENT_WORDS,
    SALT_WORDS,
    base_ratio,
    distinct_mws,
    dose_card,
    held_back,
    mw_forms,
)
from modeler_project.dataroom.model import CheckedFact, FileView
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.identity import counterions_named, salt_of, to_base
from modeler_project.inputs import current_cpf
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

BLOCK = "compound"
STAGE = "slots.compound"
PROMPT_VERSION = "slots-compound-2"          # T85: the frozen facts, not the files; the MW and the dose are code's
MW_SLOT = "compound.molecular_weight"
DOSE_SLOT = "administration.dose"
# the rule code's slots follow (the dose card's, `dataroom.dosecard`): bump it when that rule changes, so a block kept by
# its inputs (`slots.stage.inputs_key`) is worked out again
RULE_VERSION = "dosecard-t85"
CODE_SLOTS = (MW_SLOT, DOSE_SLOT)            # worked out by code from the facts, never asked of the model
# T85: the fact fields (`modeler_intake.room_specs.FIELDS`, the reading checklists' items) each slot is read from; a
# slot with none is not read from the client's files (computed, a PK-Sim default, fitted) and is not asked
FIELDS: dict[str, tuple[str, ...]] = {
    MW_SLOT: ("substance.mw",),
    "compound.lipophilicity": ("substance.logp", "substance.logd"),
    "compound.pka": ("substance.pka",),
    "compound.fraction_unbound": ("adme.fu",),
    "compound.binding_partner": ("adme.fu",),
    "compound.solubility": ("substance.solubility",),
    "compound.solubility_reference_ph": ("substance.solubility",),
    "compound.solubility_table": ("table:solubility", "substance.solubility"),
    "compound.intestinal_permeability": ("substance.permeability",),
    DOSE_SLOT: ("study.dose", "product.strength", "substance.dose_basis", "substance.salt", "substance.mw"),
}

# a file-reading agent's pool (T86's agents, until they read facts too): path -> (file, read document)
Pool = Mapping[str, tuple[FileView, SourceDocument]]


class FactPool(Mapping[str, tuple[CheckedFact, ...]]):
    """The facts a slot agent reads (T85), by the file each was read from: the room's frozen reading as its checked facts
    (`slots.stage.slot_facts`), only those that passed the room's checks. An answer's quote is checked against them,
    never against the raw file, so an agent proposes only what the reading found."""

    def __init__(self, facts: Iterable[CheckedFact]):
        by: dict[str, list[CheckedFact]] = {}
        for f in facts:
            if f.ok and f.chip is not None:
                by.setdefault(f.chip.file, []).append(f)
        self._by = {path: tuple(got) for path, got in by.items()}

    def __getitem__(self, path: str) -> tuple[CheckedFact, ...]:
        return self._by[path]

    def __iter__(self) -> Iterator[str]:
        return iter(self._by)

    def __len__(self) -> int:
        return len(self._by)

    def facts(self) -> tuple[CheckedFact, ...]:
        return tuple(f for got in self._by.values() for f in got)

    def find(self, path: str, quote: str) -> CheckedFact | None:
        """The first fact of the file whose quote holds this one (normalised as `find_quote` compares)."""
        want = unmarked(quote)
        if len(want) < 3:
            return None
        return next((f for f in self._by.get(path, ()) if want in unmarked(f.fact.quote)), None)


AnyPool = Pool | FactPool


def _locate(pool: AnyPool, path: str, quote: str) -> tuple[str, int] | None:
    """Where an answer's quote is: the place of the fact that holds it (a fact pool), or in the read file (a file pool)."""
    if isinstance(pool, FactPool):
        got = pool.find(path, quote)
        return (got.chip.part, got.chip.line) if got is not None and got.chip is not None else None
    return find_quote(pool[path][1], quote)


def _not_quoted(pool: AnyPool, path: str) -> str:
    """What an answer whose quote is not found is told."""
    if isinstance(pool, FactPool):
        return f"no fact of {path} holds the quote; copy a fact's quote exactly"
    return f"the quote is not in {path}; copy the file's words exactly"
# the words that say a value is the free base's (the dose card's, less its "equivalent to", which is read by its amount)
FREE_BASE = re.compile(r"\bfree\s+(?:base|acid|form)\b|\bas\s+(?:the\s+)?base\b|\bbase\b", re.IGNORECASE)
Form = Literal["base", "salt", ""]


class SlotAnswer(BaseModel):
    """One slot as the model submits it."""

    model_config = ConfigDict(extra="forbid")

    slot_id: str
    value: float | str | None = Field(None, description="as written in the quote; null when the pool does not give it")
    unit: str = Field("", description="as the file writes it")
    quote: str = Field("", description="the file's words that state the value, copied exactly")
    file: str = ""
    form: Form = Field("", description="salt-sensitive slots only: whose value it is, the salt's or the free base's")
    salt: str = Field("", description="when form is salt: the counterion(s) as the file names them, e.g. HCl, "
                                      "hydrochloride monohydrate; not the drug's name")
    reason: str = Field(description="plain English: why this value, from where; or why none")


class CompoundAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[SlotAnswer]


class SlotCandidate(BaseModel):
    """A slot's proposed value (decision 4: value, unit, quote, file, page, reason). For a salt-sensitive slot `value` is
    the free base's; what the file states is kept beside it (`stated_*`), with the salt and the factor used."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    slot_id: str
    value: float | str | None
    unit: str = ""
    quote: str = ""
    file: str = ""
    page: str = ""
    line: int | None = None
    reason: str
    form: Form = ""
    stated_value: float | str | None = None
    stated_unit: str = ""
    stated_form: Form = ""
    salt: str = ""
    factor: float | None = None


def compound_slots() -> tuple[Slot, ...]:
    """The Compound block's slots and every other salt-sensitive one (the dose: decision 5), in the catalog's order."""
    return tuple(s for s in slot_catalog.catalog().slots if s.building_block == BLOCK or s.salt_sensitive)


_shown = misread.shown
_number = misread.number


def _names_salt(quote: str, salt: str) -> bool:
    """The quote names the salt the answer gives: each counterion by its name or formula ("HCl" for "hydrochloride"),
    or, for a salt code does not know, its words as given."""
    named = counterions_named(salt)
    if named is None:
        return salt.strip().lower() in quote.lower()
    for key, _count in named:
        name, formula = key.split(" (", 1)[0], key.split("(", 1)[1].rstrip(")")
        if name.lower() not in quote.lower() and not re.search(r"\b" + re.escape(formula) + r"\b", quote):
            return False
    return True


def _form_problem(value: float, answer: SlotAnswer) -> str | None:
    """Whether the form the model gives fits the quote's words (code checks the label; the model only reads)."""
    quote = answer.quote
    if (eq := EQUIVALENT_WORDS.search(quote)) is not None:
        # "500 mg <salt> (equivalent to 390 mg <base>)": the amount after "equivalent to" is the form its words name
        # (the base's unless they name a salt, as the dose card reads it), the other amount the other form's
        after = eq.group(3)
        of = "salt" if SALT_WORDS.search(after) and not FREE_BASE.search(after) else "base"
        whose = of if abs(value - float(eq.group(1))) < 1e-9 else ("base" if of == "salt" else "salt")
        if answer.form != whose:
            return (f"the quote states {_shown(value)} as the {'free base' if whose == 'base' else 'salt'}'s "
                    f"(read by its 'equivalent to'): give form '{whose}'")
        return None
    if answer.form == "base" and SALT_WORDS.search(quote) and not FREE_BASE.search(quote):
        return ("the quote names a salt and no free base: give form 'salt' with the counterion, or quote the words that "
                "say it is the free base's")
    if answer.form == "salt" and FREE_BASE.search(quote) and not SALT_WORDS.search(quote):
        return "the quote says the free base and names no salt: give form 'base'"
    if answer.form == "salt" and not _names_salt(quote, answer.salt):
        return f"the quote does not name the salt '{answer.salt}': quote the words that say whose value it is"
    return None


def _checked(answer: SlotAnswer, slot: Slot | None, pool: AnyPool) -> tuple[SlotCandidate | None, list[str]]:
    """The answer as a candidate in the file's own terms (value as stated), or the problems sent back."""
    where = f"{answer.slot_id}"
    if slot is None:
        return None, [f"{where}: no such slot; the slots are listed in the task"]
    if answer.value is None:
        return SlotCandidate(slot_id=slot.id, value=None, reason=answer.reason or "not given in the pool"), []
    problems = []
    if answer.file not in pool:
        return None, [f"{where}: no file {answer.file!r} in the pool"]
    value: float | str = answer.value
    found = _locate(pool, answer.file, answer.quote)
    if found is None:
        problems.append(f"{where}: {_not_quoted(pool, answer.file)}")
    elif why := misread.exponent_lost(value, answer.quote):
        problems.append(f"{where}: {why}")
    elif not misread.stated_in(value, answer.quote):
        problems.append(f"{where}: the value {_shown(value)!r} is not in its quote")
    elif why := misread.condition_read(value, answer.unit, answer.quote, slot):
        problems.append(f"{where}: {why}")
    if slot.unit and not answer.unit.strip():
        problems.append(f"{where}: give the unit as the file writes it (the slot is in {slot.unit})")
    if slot.salt_sensitive:
        number = _number(value)
        if number is None:
            problems.append(f"{where}: give the value as a number")
        elif not answer.form:
            problems.append(f"{where}: say whose value it is (form: salt or base), from the file's words")
        elif answer.form == "salt" and not answer.salt.strip():
            problems.append(f"{where}: name the salt's counterion as the file does (e.g. HCl)")
        elif why := _form_problem(number, answer):
            problems.append(f"{where}: {why}")
        else:
            value = number
    if problems:
        return None, problems
    part, line = found  # type: ignore[misc]
    form = answer.form if slot.salt_sensitive else ""
    return SlotCandidate(slot_id=slot.id, value=value, unit=answer.unit.strip(), quote=answer.quote.strip(),
                         file=answer.file, page=part, line=line, reason=answer.reason, form=form,
                         stated_value=value, stated_unit=answer.unit.strip(), stated_form=form,
                         salt=answer.salt.strip() if form == "salt" else ""), []


def _place(f: CheckedFact) -> dict[str, Any]:
    """A fact's quote and place, as a candidate names them."""
    chip = f.chip
    return {"quote": f.fact.quote.strip(), "file": chip.file if chip else f.fact.file, "page": chip.part if chip else "",
            "line": chip.line if chip else None}


def mw_candidates(facts: Sequence[CheckedFact]) -> list[SlotCandidate]:
    """The molecular weight from the facts, by code (T85): each stated MW with its form as the dose card reads it
    (`dosecard.mw_forms`). A base's (or one no word calls a salt's: the molecule's, as the card takes it) as stated; a
    salt's as its free base's: the one the facts state beside it that it is the salt of (`identity.salt_of`), else MW(salt)
    minus the counterions its own words name (`code_readers.base_mw`, T14's rule), else no value, said."""
    forms = mw_forms(facts)
    bases = [f for f, form in forms if form != "salt"]
    salts = [f for f, form in forms if form == "salt"]
    # the drug substance named as a salt (its `substance.salt` fact): a molecular weight no word places is then not
    # taken for the molecule's (T66: the hydrochloride's 165.62 went to the CPF as the free base's)
    named = next((f.fact.value for f in facts if f.ok and f.fact.field == "substance.salt" and SALT_WORDS.search(f.fact.value)
                  and not FREE_BASE.search(f.fact.value)), "")
    # or a salt the dose's words name ("500 mg metformin hydrochloride"): the drug is given as a salt
    named = named or next((m.group(0) for f in facts if f.ok and f.fact.field in DOSE_FIELDS
                           if (m := SALT_WORDS.search(f.fact.quote))), "")
    out: list[SlotCandidate] = []
    for f, form in forms:
        value, unit, written = float(f.number), f.fact.unit.strip(), f"{f.fact.value} {f.fact.unit}".strip()  # type: ignore[arg-type]
        # its own quote naming a salt counts too ("165.62 g/mol (hydrochloride)"): words the form reading does not use
        quoted = next((m.group(0) for m in [SALT_WORDS.search(f.fact.quote)] if m), "")
        if not form and (named or quoted) and not any(salt_of(s.number, value) for s in salts):  # type: ignore[arg-type]
            out.append(SlotCandidate(slot_id=MW_SLOT, value=None, stated_value=value, stated_unit=unit, reason=(
                f"no word says whether {written} is the salt's or the free base's, and the drug substance is named as a "
                f"salt ({named or quoted}): which it is, is a person's to say (PK-Sim needs the free base's)"), **_place(f)))
            continue
        if form != "salt":
            out.append(SlotCandidate(slot_id=MW_SLOT, value=value, unit=unit, form="base", stated_value=value,
                                     stated_unit=unit, stated_form="base" if form else "", reason=(
                                         f"the free base's molecular weight, {written}, as the reading of the file gives it"
                                         if form else f"the molecular weight {written}, with no salt named beside it: the "
                                         "molecule's, as the dose card reads it"), **_place(f)))
            continue
        stated = {"slot_id": MW_SLOT, "unit": unit, "stated_value": value, "stated_unit": unit, "stated_form": "salt",
                  "salt": f.fact.note.strip(), **_place(f)}
        pairs = distinct_mws([b for b in bases if salt_of(value, b.number)])  # type: ignore[arg-type]
        if len(pairs) == 1:
            base = float(pairs[0].number)  # type: ignore[arg-type]
            how = (f"the file states the free base's beside it, {pairs[0].fact.value} {pairs[0].fact.unit}".strip()
                   + f" ({written} is it plus the {salt_of(value, base)})")
        elif len(pairs) > 1:
            out.append(SlotCandidate(value=None, reason=(
                f"{written} is the salt's; the facts give more than one free base it is the salt of ("
                + ", ".join(b.fact.value for b in pairs) + "): the free base's is chosen by a person"), **stated))
            continue
        elif (got := base_mw(value, f.fact.note)) is not None:
            base, how = got[0], f"MW(salt) minus its counterions: {got[1]} = {got[0]:g} {unit}".strip()
        else:
            out.append(SlotCandidate(value=None, reason=(
                f"{written} is the salt's molecular weight; PK-Sim needs the free base's, and neither the facts state it "
                "nor can code read the salt's counterion from its words: the free base's molecular weight is asked, not "
                "guessed"), **stated))
            continue
        out.append(SlotCandidate(value=base, form="base", factor=to_base(1.0, mw_base=base, mw_salt=value), reason=(
            f"{written} is the salt's; PK-Sim models the free base: {how}"), **stated))
    return out


DOSE_FIELDS = ("study.dose", "product.strength")


def dose_candidates(facts: Sequence[CheckedFact]) -> list[SlotCandidate]:
    """The dose from the facts, by code (T85): each dose they state (each `study.dose`, else each `product.strength`, as
    the card takes a dose) as the room's dose card works it out on the same facts (`dosecard.dose_card`, no person's
    decision): its free base amount through `identity.to_base`, or no value with the card's reason. The slot's dose and
    the card's cannot differ on one reading."""
    ok = [f for f in facts if f.ok]
    # each dose the study states; with none, the first strength, as the card takes it (a product's strengths are not
    # each a dose: every candidate is held against the arms' records, T69)
    doses = ([f for f in ok if f.fact.field == "study.dose" and f.number is not None]
             or [f for f in ok if f.fact.field == "product.strength" and f.number is not None][:1])
    rest = [f for f in ok if f.fact.field not in DOSE_FIELDS]
    out: list[SlotCandidate] = []
    for d in doses:
        card, problems = dose_card([d, *rest])
        if card is None:
            continue
        written_unit = dose_unit(d.fact.unit, d.fact.value).lower().replace("μ", "µ")
        unit = "mg" if written_unit in ("mg", "g", "µg", "mcg", "ug") else written_unit
        value = card.dose_as_base_mg
        why = "; ".join(p.message for p in problems) or held_back(card)
        stated_form: Form = card.basis_read if card.basis_read in ("salt", "base") else ""  # type: ignore[assignment]
        out.append(SlotCandidate(
            slot_id=DOSE_SLOT, value=value, unit=unit, form="base" if value is not None else "",
            stated_value=d.number, stated_unit=d.fact.unit.strip() or written_unit, stated_form=stated_form,
            salt=card.salt if stated_form == "salt" else "", factor=base_ratio(card),
            reason=(f"the dose card's reading of the facts: {card.rule}" if value is not None and card.rule else
                    f"the dose card's reading of the facts: {card.dose_written} is the molecule's dose" if value is not None
                    else f"the dose card's reading of the facts: {why or 'its free base amount is not known'}"),
            **_place(d)))
    return out


def code_candidates(facts: Sequence[CheckedFact]) -> list[SlotCandidate]:
    """The slots code works out from the facts: the molecular weight and the dose (the salt rule)."""
    return [*mw_candidates(facts), *dose_candidates(facts)]


def candidates(answer: CompoundAnswer, pool: AnyPool, slots: Sequence[Slot] | None = None,
               known: misread.Known | None = None) -> tuple[tuple[SlotCandidate, ...], list[str]]:
    """Code's reading of the model's answer, with code's own slots (`code_candidates`, from a fact pool's facts): one
    candidate or more per slot, and a candidate with no value for each slot the answer left out or that code refused,
    saying which and why (decision 3: no slot ends empty and unnoticed). One value stated twice is one candidate; a value
    the model already holds for its slot (`known`, `misread.known_values`) is not offered again (T16)."""
    slots = tuple(slots if slots is not None else compound_slots())
    by_id = {s.id: s for s in slots}
    checked: list[SlotCandidate] = []
    problems: list[str] = []
    refused: dict[str, list[str]] = {}
    for a in answer.slots:
        if a.slot_id in CODE_SLOTS:
            c, why = None, [f"{a.slot_id}: code works it out from the facts (the salt rule); leave it out"]
        else:
            c, why = _checked(a, by_id.get(a.slot_id), pool)
        problems += why
        refused.setdefault(a.slot_id, []).extend(w.split(": ", 1)[-1] for w in why)
        if c is not None:
            checked.append(c)
    if isinstance(pool, FactPool):
        checked += [c for c in code_candidates(pool.facts()) if c.slot_id in by_id]
    for s in slots:
        if s.id not in CODE_SLOTS and not FIELDS.get(s.id) and s.id not in refused:
            refused[s.id] = [(f"no reading checklist item reads it from the client's files (if silent: "
                              f"{s.if_silent.replace('_', ' ')})")]
    return per_slot(slots, checked, refused, known), problems


def per_slot(slots: Sequence[Slot], checked: Sequence[SlotCandidate], refused: Mapping[str, Sequence[str]],
             known: misread.Known | None = None) -> tuple[SlotCandidate, ...]:
    """The candidates in the slots' order: one value stated twice is one candidate, a value the model already holds
    is not offered again, and a slot with no candidate gets one with no value that says why (refused, or not answered)."""
    checked = misread.merge_duplicates(checked)
    out: list[SlotCandidate] = []
    for s in slots:
        mine = [c for c in checked if c.slot_id == s.id]
        mine, held = (list(x) for x in misread.split_known(mine, known))
        if held and not mine:  # every value stated is the model's already: said, not asked again
            mine = [SlotCandidate(slot_id=s.id, value=None, reason=misread.in_model_note(held))]
        if not mine and refused.get(s.id):
            mine = [SlotCandidate(slot_id=s.id, value=None, reason=(
                "the agent's answer was refused by code's checks: " + "; ".join(refused[s.id])))]
        out += mine or [SlotCandidate(slot_id=s.id, value=None, reason="the agent did not answer this slot; "
                                      f"if silent: {s.if_silent.replace('_', ' ')}")]
    return tuple(out)


_SYSTEM = """You fill the Compound building block of a PBPK model (PK-Sim) from the facts a reading of the client's
files found. You are given the slots and the facts, each with its file and its quote. Submit once with submit_compound,
one entry per slot: the value as the fact states it, its unit as written, the quote (the fact's quote, or the part of it
that states the value, copied exactly), the fact's file, and a short plain-English reason. A slot no fact gives: value
null, and say so in the reason. Two facts with different values for one slot: submit both. Never compute or convert a
value: give what the fact states. The molecular weight and the dose are worked out by code from the facts (the salt
rule): do not submit them."""


def _facts_text(facts: Sequence[CheckedFact]) -> str:
    """The facts as the agent is given them: file, field, subject, value and unit, note, quote."""
    lines = []
    for f in facts:
        fact, chip = f.fact, f.chip
        head = f"{fact.field}" + (f" ({fact.subject})" if fact.subject else "")
        said = f"{fact.value} {fact.unit}".strip() + (f"; note: {fact.note}" if fact.note else "")
        lines.append(f"- file {chip.file if chip else fact.file!r} | {head}: {said} | quote: \"{fact.quote.strip()}\"")
    return "\n".join(lines)


def _task(slots: Sequence[Slot], facts: Sequence[CheckedFact]) -> str:
    lines = ["Slots:"]
    for s in slots:
        lines.append(f"- {s.id}: {s.label}" + (f" [{s.unit}]" if s.unit else ""))
    lines.append("\nFacts the reading found:\n" + _facts_text(facts) if facts else "\nThe reading found no fact for these slots.")
    return "\n".join(lines)


def _for(slots: Sequence[Slot], fields: Mapping[str, Sequence[str]], pool: FactPool) -> list[CheckedFact]:
    """The facts of the fields these slots are read from, in the reading's order."""
    wanted = {field for s in slots for field in fields.get(s.id, ())}
    return [f for f in pool.facts() if f.fact.field in wanted]


NOT_ASKED = LoopOutcome(status="COMPLETED", final_text="", turns=0)


def fill_compound(model: ChatModel, pool: FactPool, *, slots: Sequence[Slot] | None = None,
                  loop: Callable[..., LoopOutcome] | None = None, known: misread.Known | None = None
                  ) -> tuple[tuple[SlotCandidate, ...], LoopOutcome]:
    """The Compound slots from the facts: code's (the MW and the dose) and the model's, asked over the facts of their
    fields with the submit tool only (no file tool: T85); the model is not asked when no fact is of its slots
    (`NOT_ASKED`). `loop(saved, **kw)` runs the conversation (the room's, with its step log); default `run_tool_loop`."""
    slots = tuple(slots if slots is not None else compound_slots())
    asked = tuple(s for s in slots if s.id not in CODE_SLOTS and FIELDS.get(s.id))
    facts = _for(asked, FIELDS, pool)
    saved: list[CompoundAnswer] = []

    def submit(**arguments: Any) -> str:
        try:
            answer = CompoundAnswer.model_validate(arguments)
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
        tool = Tool("submit_compound", "Submit the Compound slots: {slots: [{slot_id, value, unit, quote, file, reason}]}.",
                    CompoundAnswer.model_json_schema(), submit)
        kw: dict[str, Any] = {"system": _SYSTEM, "user": _task(asked, facts), "tools": [tool]}
        outcome = loop(saved, **kw) if loop else run_tool_loop(model, on_restart=saved.clear, **kw)
    answer = saved[0] if saved else CompoundAnswer(slots=[])
    return candidates(answer, pool, slots, known)[0], outcome


def model_values(store: DataRoomStore) -> dict[str, list[tuple[Any, str | None]]]:
    """The values the project's model (its current CPF) holds, by slot: a slot agent does not ask for them again."""
    cpf = current_cpf(store.ws)
    return misread.known_values(cpf.parameters) if cpf is not None else {}


def store_candidates(store: DataRoomStore, block: str, stage: str, prompt: str, got: Sequence[SlotCandidate],
                     outcome: LoopOutcome, model: ChatModel, *, actor: str, inputs: str) -> None:
    """A block's candidates stored as its agent's; one the model was not asked of (`NOT_ASKED`) as code's."""
    if outcome is NOT_ASKED:
        who = ident = "code"
    else:
        who = outcome.answered_by or getattr(model, "label", "") or f"{model.provider}/{model.model}"
        ident = outcome.answered_on or f"{model.provider}/{model.model}"
    store.put_slot_candidates(block, [c.model_dump(mode="json") for c in got],
                              agent={"model": ident, "label": who, "prompt": prompt, "by": actor,
                                     "inputs": inputs if outcome.status != "LLM_UNAVAILABLE" else ""})
    if outcome is not NOT_ASKED:
        store.record_author(stage=stage, file="", model=who, identity=ident, prompt=prompt)


def run_compound(store: DataRoomStore, model: ChatModel, *, actor: str, facts: Sequence[CheckedFact],
                 inputs: str = "") -> tuple[SlotCandidate, ...]:
    """The Compound agent over the room's frozen facts (`slots.stage.slot_facts`), its candidates stored as the agent's."""

    def loop(saved: list[BaseModel], **kw: Any) -> LoopOutcome:
        return _loop(store, STAGE, "", model, saved, **kw)

    got, outcome = fill_compound(model, FactPool(facts), loop=loop, known=model_values(store))
    store_candidates(store, BLOCK, STAGE, PROMPT_VERSION, got, outcome, model, actor=actor, inputs=inputs)
    return got
