"""Misreadings a slot agent's answer is checked for before a candidate is offered (T16; owner, 2026-12-08, from T3).

Every slot agent (Compound, ADME, ...) runs its answers through these, in code:
- **an exponent or decimal lost** (T3-S9: Caco-2 "6 cm/s" for "0.6 x 10^-6 cm/s"): the value has the quote's digits
  but not its power of ten;
- **a table header or a test condition read as the value** (T3-S11: "37 C in Medium" offered as a solubility): the
  value is written in the quote only as a temperature or a stirring speed, and the slot is neither;
- **one value twice** (T3-P2: duplicated solubility rows "Water | 350"): two candidates for one slot with the same
  value and unit become one, the other place named in its reason;
- **a value already in the model** (T3-P4: "pKa: acidic or basic?" asked for 12.4 after the client's 12.4 is in the
  model): a candidate whose value the model already holds as measured for that slot is not asked again.
Each refusal says why in plain English, so the agent can fix its answer or a person sees why there is no candidate.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from modeler_project.dataroom.extract import value_in_quote
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

if TYPE_CHECKING:
    from modeler_agents.slots.compound import SlotCandidate

# "0.6 x 10^-6", "0.6 × 10-6", "0.6*10**-6", "0.6·10⁻⁶" (NFKC: ⁻⁶ → −6) and "6E-7": the exponent follows a caret or
# "**", or is signed and written against the 10 ("3 x 100 mL" and "2 x 10 400 mg" are not powers of ten)
_TIMES_TEN = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?)\s*[x×*·]\s*10"
                        r"(?:\s*(?:\^|\*\*)\s*\(?\s*([-+]?\d{1,3})\)?|([-+]\d{1,3}))(?![\d.])")
_E_NOTATION = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?)[eE]([-+]?\d{1,3})(?![\w.])")
MAX_EXPONENT = 300
# a test condition, not a quantity a slot holds: a temperature ("37 C", "37 °C", "25ºC") or a stirring speed
_CONDITION = r"\s*(?:(?:°|º|˚|deg(?:rees?)?\s*)?\s*(?:C|F|K)\b(?!\w)|rpm\b)"
_TEMPERATURE_UNIT = re.compile(r"^(?:°|º|˚|deg(?:rees?)?\s*)?\s*(?:C|F|K|celsius|kelvin|fahrenheit)$|^rpm$", re.IGNORECASE)
SAME = 1e-6  # relative: two numbers are one value


def _text(quote: str) -> str:
    return unicodedata.normalize("NFKC", quote).replace("−", "-")


def number(value: Any) -> float | None:
    """A value as a number (a number sent as text included), or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def shown(value: float | str) -> str:
    return f"{value:g}" if isinstance(value, float | int) else str(value)


def scientific(quote: str) -> list[tuple[str, float]]:
    """The numbers the quote writes with a power of ten, as written and as their value."""
    text = _text(quote)
    out = []
    for m in _TIMES_TEN.finditer(text):
        if abs(exp := int(m.group(2) or m.group(3))) <= MAX_EXPONENT:
            out.append((m.group(0).strip(), float(m.group(1)) * 10.0 ** exp))
    for m in _E_NOTATION.finditer(text):
        if abs(exp := int(m.group(2))) <= MAX_EXPONENT:
            out.append((m.group(0), float(m.group(1)) * 10.0 ** exp))
    return out


def _without_scientific(quote: str) -> str:
    text = _text(quote)
    for pattern in (_TIMES_TEN, _E_NOTATION):
        text = pattern.sub(" ", text)
    return text


def stated_in(value: float | str, quote: str) -> bool:
    """The value is written in its quote: as T14 checks it (`value_in_quote`), or as one of the quote's numbers written
    with a power of ten ("0.6 x 10^-6" states 6e-07)."""
    x = number(value)
    if x is not None and any(math.isclose(x, v, rel_tol=SAME) for _, v in scientific(quote)):
        return True
    return value_in_quote(shown(value), quote)


def exponent_lost(value: float | str, quote: str) -> str | None:
    """Why the value has lost the quote's exponent or decimal, or None: it differs from a number the quote writes with
    a power of ten by a power of ten only (6 or 0.6 for "0.6 x 10^-6"), and the quote does not state it as it is
    elsewhere ("efflux ratio 12" beside "1.2 x 10^-6")."""
    x = number(value)
    found = scientific(quote)
    if x is None or x == 0 or any(math.isclose(x, v, rel_tol=SAME) for _, v in found):
        return None
    if value_in_quote(shown(value), _without_scientific(quote)):
        return None  # the value is written as it is, outside the powers of ten ("6" in "10^-6" does not count)
    for written, v in found:
        if v == 0:
            continue
        decades = math.log10(abs(x / v))
        if abs(decades - round(decades)) < 1e-6:
            return (f"the quote writes {written} (= {v:g}); the value {shown(value)} has lost its exponent or decimal: "
                    f"give {v:g}")
    return None


def condition_read(value: float | str, unit: str, quote: str, slot: Slot) -> str | None:
    """Why the value is a test condition (a temperature, a stirring speed: a table's header or a column's condition)
    and not the slot's quantity, or None: the answer's unit is a temperature or a speed, or every place the quote
    writes the value is followed by one ("25 mg/mL at 25 °C" is a solubility; "37 C in Medium" is not)."""
    if slot.unit and _TEMPERATURE_UNIT.match(slot.unit.strip()):
        return None
    written = shown(value)
    text = _text(quote)
    ends = [m.end() for m in re.finditer(r"(?<![\w.])" + re.escape(written) + r"(?!\w|\.\d)", text)]
    as_condition = bool(ends) and all(re.match(_CONDITION, text[end:]) for end in ends)
    if _TEMPERATURE_UNIT.match(unit.strip()) or as_condition:
        return (f"{written} {unit.strip()}".strip() + f" in '{quote.strip()}' is a test condition (a temperature or "
                f"a stirring speed, e.g. a table's header), not the {slot.label.lower()}: give the value the table "
                "states under it, or none")
    return None


def _unit_key(unit: str | None) -> str:
    u = (unit or "").strip().lower()
    return "" if u in ("", "dimensionless", "-", "none", "fraction") else u


def _same(a: Any, b: Any) -> bool:
    x, y = number(a), number(b)
    if x is not None and y is not None:
        return math.isclose(x, y, rel_tol=SAME, abs_tol=1e-12)
    return str(a).strip().lower() == str(b).strip().lower()


def _where(c: SlotCandidate) -> str:
    return f"{c.file}" + (f", {c.page}" if c.page else "") + (f": '{c.quote}'" if c.quote else "")


def merge_duplicates(candidates: Iterable[SlotCandidate]) -> tuple[SlotCandidate, ...]:
    """One candidate per value of a slot: a second with the same value and unit (the same table row read twice, or the
    same value in two files) is folded into the first, whose reason names the other place."""
    out: list[SlotCandidate] = []
    for c in candidates:
        first = next((i for i, o in enumerate(out) if c.value is not None and o.value is not None
                      and o.slot_id == c.slot_id and _same(o.value, c.value) and _unit_key(o.unit) == _unit_key(c.unit)
                      and o.form == c.form), None)
        if first is None:
            out.append(c)
        elif _where(c) != _where(out[first]):
            o = out[first]
            out[first] = o.model_copy(update={"reason": f"{o.reason}. The same value is also stated in {_where(c)}"})
    return tuple(out)


Known = Mapping[str, Sequence[tuple[Any, str | None]]]


def known_values(parameters: Iterable[Any]) -> dict[str, list[tuple[Any, str | None]]]:
    """The measured values the model holds, by the slot their CPF id fills (a CPF's `parameters`: id, value, unit,
    status): FIXED ones only, and no alternative (`id@name`). A predicted, fitted or derived value that a file states as
    measured is still offered: the file's value and its quote are new evidence."""
    out: dict[str, list[tuple[Any, str | None]]] = {}
    for p in parameters:
        status = getattr(p.status, "value", p.status)
        if p.value is None or "@" in p.id or status != "FIXED" or (slot := slot_catalog.for_id(p.id)) is None:
            continue
        out.setdefault(slot.id, []).append((p.value, p.unit))
    return out


def in_model(c: SlotCandidate, known: Known) -> bool:
    """The candidate's value is one the model already holds for its slot, in the same unit (a value in another unit is
    left to the verifier, which converts)."""
    if c.value is None:
        return False
    return any(_same(c.value, v) and _unit_key(c.unit) == _unit_key(u) for v, u in known.get(c.slot_id, ()))


def split_known(candidates: Iterable[SlotCandidate], known: Known | None
                ) -> tuple[tuple[SlotCandidate, ...], tuple[SlotCandidate, ...]]:
    """The candidates to offer, and those whose value the model already holds for that slot (not asked again)."""
    offer, held = [], []
    for c in candidates:
        (held if known and in_model(c, known) else offer).append(c)
    return tuple(offer), tuple(held)


def in_model_note(held: Sequence[SlotCandidate]) -> str:
    """Why a slot has no value to ask when every value the files state for it is the model's already."""
    said = "; ".join(f"{shown(c.value)} {c.unit}".strip() + f" ({_where(c)})" for c in held if c.value is not None)
    return f"already in the model, not asked again: {said}"
