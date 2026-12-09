"""The Compound slot agent (T14; plan 2026-12-05 slot-first Data room, decisions 1, 4, 5).

Given the Compound building block's slots (and every other salt-sensitive slot: the dose) and the data pool, the model
reads the files freely and answers through one submit tool: per slot a value, its unit, the quote it is written in,
the file, and a plain-English reason; for a salt-sensitive slot also whose form the value is (the salt's or the free
base's) and the salt's counterion. Code checks each answer (the slot exists, the quote is in the file, the value in
the quote, a salt-sensitive value says its form) and sends problems back to the model.

The salt rule is code's, never the model's (decision 5: the salt factor applies to MW and dose). PK-Sim models the
free base, so:
- a molecular weight stated for the salt becomes the free base's: MW(salt) minus its counterions (`identity.base_of`,
  the counterion masses T25 added for the structure check);
- a dose stated as the salt becomes the free base's by the same factor: dose × MW(base) / MW(salt) (`identity.to_base`,
  T25's dose rule). The pair is the delivery's: a salt MW with its computed base, else a base MW with its salt's.
What cannot be computed (a counterion not listed, no molecular weight) is said in the reason and the value left out,
never guessed; two molecular weight pairs for one salt leave the factor to a person. The output is a slot candidate
stored in the Data room (`DataRoomStore.put_slot_candidates`); nothing here writes the CPF. The room's dose card (T25,
`dataroom/dosecard.py`) still reads the extraction's facts on its own. Both take the same rule (dose × MW base / MW salt),
the same salt/base bounds and the same words for a salt and an "equivalent to"; given a stated base and salt MW, both
pair them the same way. They can differ where the card has no base MW and the agent computes it from the counterion
table (the card then asks for it).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_agents.dataroom.stages import _doc_tools, _loop, _used_files
from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_agents.slots import misread
from modeler_intake.room import find_quote
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom.dosecard import EQUIVALENT_WORDS, SALT_WORDS
from modeler_project.dataroom.model import FileView
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.identity import base_of, counterions_named, salt_mw_of, to_base
from modeler_project.inputs import current_cpf
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

BLOCK = "compound"
STAGE = "slots.compound"
PROMPT_VERSION = "slots-compound-1"
MW_SLOT = "compound.molecular_weight"
DOSE_SLOT = "administration.dose"

Pool = Mapping[str, tuple[FileView, SourceDocument]]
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


def _decimals(value: float) -> int:
    text = f"{value:g}"
    return len(text.split(".", 1)[1]) if "." in text and "e" not in text else 0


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


def _checked(answer: SlotAnswer, slot: Slot | None, pool: Pool) -> tuple[SlotCandidate | None, list[str]]:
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
    found = find_quote(pool[answer.file][1], answer.quote)
    if found is None:
        problems.append(f"{where}: the quote is not in {answer.file}; copy the file's words exactly")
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


def _as_base_mw(c: SlotCandidate) -> SlotCandidate:
    """A salt's molecular weight as the free base's (counterions subtracted), or no value with the reason."""
    if c.stated_form != "salt" or not isinstance(c.stated_value, float | int):
        return c
    got = base_of(float(c.stated_value), c.salt)
    if got is None:
        return c.model_copy(update={"value": None, "form": "", "reason": (
            f"{c.reason}. The file gives the salt's molecular weight ({_shown(c.stated_value)} {c.unit}, {c.salt}); "
            f"PK-Sim needs the free base's, and code cannot read the counterion '{c.salt}': the free base's "
            "molecular weight is asked, not guessed")})
    base, arithmetic = got
    base = round(base, max(2, _decimals(float(c.stated_value))))
    return c.model_copy(update={"value": base, "form": "base", "factor": base / float(c.stated_value), "reason": (
        f"{c.reason}. The file gives the salt's molecular weight ({c.salt}); PK-Sim models the free base: "
        f"{arithmetic} = {base:g} {c.unit} of the free base")})


def _mw_pairs(mws: Sequence[SlotCandidate], salt: str) -> list[tuple[float, float]]:
    """The (MW base, MW salt) pairs the delivery gives for the dose's salt: a stated base and a stated salt MW (as the
    dose card pairs them), else a salt MW with its computed base, else a base MW with the dose's counterions added."""
    want = counterions_named(salt)
    salts = [c for c in mws if c.stated_form == "salt" and want is not None and counterions_named(c.salt) == want
             and isinstance(c.stated_value, float | int)]
    bases = [float(c.stated_value) for c in mws if c.stated_form == "base" and isinstance(c.stated_value, float | int)]
    if salts and bases:
        pairs = [(b, float(c.stated_value)) for b in bases for c in salts]  # type: ignore[arg-type]
    elif salts:
        pairs = [(float(c.value), float(c.stated_value)) for c in salts if isinstance(c.value, float | int)]  # type: ignore[arg-type]
    else:
        pairs = [(b, round(m, max(2, _decimals(b)))) for b in bases if (m := salt_mw_of(b, salt)) is not None]
    return list(dict.fromkeys(pairs))


def _as_base_dose(c: SlotCandidate, mws: Sequence[SlotCandidate]) -> SlotCandidate:
    """A salt's dose as the free base's, by the molecular weights' factor (T25's rule), or no value with the reason."""
    if c.stated_form != "salt" or not isinstance(c.stated_value, float | int):
        return c
    stated = f"The dose {_shown(c.stated_value)} {c.unit} is the salt's ({c.salt}); PK-Sim's dose is the free base's"
    pairs = _mw_pairs(mws, c.salt)
    if len(pairs) > 1:
        shown = "; ".join(f"MW(base) {b:g} / MW(salt) {m:g}" for b, m in pairs)
        return c.model_copy(update={"value": None, "form": "", "reason": (
            f"{c.reason}. {stated}, and the pool gives more than one molecular weight pair ({shown}): the factor "
            "is chosen by a person")})
    dose = to_base(float(c.stated_value), mw_base=pairs[0][0], mw_salt=pairs[0][1]) if pairs else None
    if dose is None:
        return c.model_copy(update={"value": None, "form": "", "reason": (
            f"{c.reason}. {stated} (dose × MW base / MW salt), and the pool gives no molecular weight pair for this "
            "salt: the factor is asked, not guessed")})
    base, salt_mw = pairs[0]
    dose = round(dose, 4)
    return c.model_copy(update={"value": dose, "form": "base", "factor": base / salt_mw, "reason": (
        f"{c.reason}. {_shown(c.stated_value)} {c.unit} of the salt ({c.salt}) × MW(base) {base:g} / MW(salt) "
        f"{salt_mw:g} = {dose:g} {c.unit} of the free base")})


def candidates(answer: CompoundAnswer, pool: Pool, slots: Sequence[Slot] | None = None,
               known: misread.Known | None = None) -> tuple[tuple[SlotCandidate, ...], list[str]]:
    """Code's reading of the model's answer: one candidate or more per slot, the salt rule applied, and a candidate
    with no value for each slot the answer left out or that code refused, saying which and why (decision 3: no slot
    ends empty and unnoticed). One value stated twice is one candidate; a value the model already holds for its slot
    (`known`, `misread.known_values`) is not offered again (T16)."""
    slots = tuple(slots if slots is not None else compound_slots())
    by_id = {s.id: s for s in slots}
    checked: list[SlotCandidate] = []
    problems: list[str] = []
    refused: dict[str, list[str]] = {}
    for a in answer.slots:
        c, why = _checked(a, by_id.get(a.slot_id), pool)
        problems += why
        refused.setdefault(a.slot_id, []).extend(w.split(": ", 1)[-1] for w in why)
        if c is not None:
            checked.append(c)
    checked = [_as_base_mw(c) if c.slot_id == MW_SLOT else c for c in checked]
    mws = [c for c in checked if c.slot_id == MW_SLOT]
    checked = [_as_base_dose(c, mws) if c.slot_id == DOSE_SLOT else c for c in checked]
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


_SYSTEM = """You fill the Compound building block of a PBPK model (PK-Sim) from a client's files.
You are given the slots and the files. Read the files with the tools, then submit once with submit_compound, one entry
per slot: the value as the file writes it, its unit, the quote (the file's words, copied exactly) and the file, and a
short plain-English reason. A slot the files do not give: value null, and say so in the reason. Two different values for
one slot: submit both. Never compute or convert a value: give what the file states. For a slot marked salt-sensitive,
say whose value it is (form "salt" or "base") from the file's words, and for a salt the counterion as the file names it
(e.g. "HCl", "hydrochloride"), not the drug's name; code converts it to the free base."""


def _task(slots: Sequence[Slot], pool: Pool) -> str:
    lines = ["Slots:"]
    for s in slots:
        lines.append(f"- {s.id}: {s.label}" + (f" [{s.unit}]" if s.unit else "")
                     + (" (salt-sensitive)" if s.salt_sensitive else ""))
    lines.append("\nFiles in the pool: " + ", ".join(pool) if pool else "\nThe pool has no readable file.")
    return "\n".join(lines)


def fill_compound(model: ChatModel, pool: Pool, *, slots: Sequence[Slot] | None = None,
                  loop: Callable[..., LoopOutcome] | None = None, known: misread.Known | None = None
                  ) -> tuple[tuple[SlotCandidate, ...], LoopOutcome]:
    """Ask the model for the Compound slots from the pool; the candidates are code's reading of its last answer.
    `loop(saved, **kw)` runs the conversation (the room's, with its step log); default `run_tool_loop`."""
    slots = tuple(slots if slots is not None else compound_slots())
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

    tool = Tool("submit_compound", "Submit the Compound slots: {slots: [{slot_id, value, unit, quote, file, form, "
                "salt, reason}]}.", CompoundAnswer.model_json_schema(), submit)
    tools = [*_doc_tools(dict(pool)), tool]
    kw: dict[str, Any] = {"system": _SYSTEM, "user": _task(slots, pool), "tools": tools}
    outcome = loop(saved, **kw) if loop else run_tool_loop(model, on_restart=saved.clear, **kw)
    answer = saved[0] if saved else CompoundAnswer(slots=[])
    return candidates(answer, pool, slots, known)[0], outcome


def model_values(store: DataRoomStore) -> dict[str, list[tuple[Any, str | None]]]:
    """The values the project's model (its current CPF) holds, by slot: a slot agent does not ask for them again."""
    cpf = current_cpf(store.ws)
    return misread.known_values(cpf.parameters) if cpf is not None else {}


def run_compound(store: DataRoomStore, model: ChatModel, *, actor: str, pool: Pool | None = None,
                 inputs: str = "") -> tuple[SlotCandidate, ...]:
    """The Compound agent over the room's pool (the files read and used), its candidates stored as the agent's."""
    pool = _used_files(store) if pool is None else pool

    def loop(saved: list[BaseModel], **kw: Any) -> LoopOutcome:
        return _loop(store, STAGE, "", model, saved, **kw)

    got, outcome = fill_compound(model, pool, loop=loop, known=model_values(store))
    who = outcome.answered_by or getattr(model, "label", "") or f"{model.provider}/{model.model}"
    ident = outcome.answered_on or f"{model.provider}/{model.model}"
    store.put_slot_candidates(BLOCK, [c.model_dump(mode="json") for c in got],
                              agent={"model": ident, "label": who, "prompt": PROMPT_VERSION, "by": actor,
                                     "inputs": inputs if outcome.status != "LLM_UNAVAILABLE" else ""})
    store.record_author(stage=STAGE, file="", model=who, identity=ident, prompt=PROMPT_VERSION)
    return got
