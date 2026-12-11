"""The dose in both bases, salt and free base (plan 2026-11-26 §7 phase 3; the corpus audit's R14: "when the MW basis
changes, recompute the molar dose automatically and record both bases"; P01's model was given a salt dose against the
base's molecular weight, +46 % molar dose).

PK-Sim models the molecule, so the compound's molecular weight is the free base's and the dose it is given must be the
base's too. From the delivery's quoted facts, code reads:

- the dose as written (`study.dose`, else the first `product.strength`) and its basis: the `substance.dose_basis` fact,
  else the dose's own words ("equivalent to 90 mg <base>", "as the free base" → base; "100 mg hydrochloride" → salt);
- each molecular weight (`substance.mw`), the salt's or the base's by its own words (a salt's name, "free base");
- the salt form (`substance.salt`).

When the dose is the salt's and both molecular weights are known, the base dose is dose × MW(base) / MW(salt), and
the molar dose dose(base) / MW(base). What is not known is said, never assumed: a salt form with no stated basis, a
salt dose with a molecular weight missing, a "salt" lighter than its base.

T25 (T3-M6, real PK-Sim): "500 mg metformin hydrochloride (equivalent to 390 mg metformin)" was read as a base dose
(its "equivalent to") and PK-Sim was given 500 mg of the free base (1.28x). An "equivalent to N mg" now says which
basis the written dose is by N: N the dose itself, the dose is the base's; N another amount, the dose is the other
form's and N is stated for the form it names. A person can set the basis in the room (decision `dose-basis`, theirs on
the card); while a salt is in play the room asks for that decision.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from modeler_project.dataroom.administration import dose_unit
from modeler_project.dataroom.model import CheckedFact, Chip, DoseCard, Option, Problem, RoomDecision
from modeler_project.identity import SALT_PER_BASE, salt_of

DECISION = "dose-basis"
# "equivalent to 390 mg metformin", "equiv. 90 mg base": the amount, its unit (an amount, not "mg/kg") and the words after
# it (up to a bracket); an amount written before it ("500 mg <salt> (each equivalent to …") is the one it is equivalent to
_AMOUNT = r"(\d+(?:\.\d+)?)\s*(mg|g|µg|mcg|ug)(?![/\w])"
_EQUIVALENT = re.compile(r"(?i)\bequiv(?:alent|\.)?\s+(?:to\s+)?" + _AMOUNT + r"([^);\]]{0,60})")
_BEFORE = re.compile(r"(?i)" + _AMOUNT)
_MG = {"mg": 1.0, "g": 1000.0, "µg": 0.001, "mcg": 0.001, "ug": 0.001}
# a salt weighs more than its base, within reason: an equivalent amount outside these ratios is not read as the other
# form's (one bound for the room's dose card and the slot agents, T14)
_SALT_PER_BASE = SALT_PER_BASE
# an equivalent amount and the conversion agree within this (rounding on a label: 390 for 389.9)
_EQUIVALENT_TOLERANCE = 0.02

_SALT = re.compile(r"\bsalt\b|hydrochloride|\bHCl\b|mesylate|mesilate|besylate|besilate|maleate|fumarate|tartrate|citrate|"
                   r"succinate|sulfate|sulphate|phosphate|acetate|tosylate|hydrobromide|bromide|chloride|\bsodium\b|"
                   r"potassium|calcium|magnesium|meglumine|tromethamine|hydrate", re.IGNORECASE)
_BASE = re.compile(r"\bfree\s+(?:base|acid|form)\b|\bas\s+(?:the\s+)?base\b|\bbase\b|equivalent\s+to|\bequiv\.?\b",
                   re.IGNORECASE)

# the words that say a salt or the free base, for the slot agents' checks too (T14)
SALT_WORDS, BASE_WORDS, EQUIVALENT_WORDS = _SALT, _BASE, _EQUIVALENT


def _form(f: CheckedFact) -> str:
    """A molecular weight's form, 'base', 'salt' or '', by what the fact is about (its value, subject and note; not its
    quote, which often names both forms: "the hydrochloride (393.9) … the free base (357.4)")."""
    words = f"{f.fact.value} {f.fact.subject} {f.fact.note}"
    if re.search(r"(?i)free\s+(?:base|acid)|\bbase\b", words):
        return "base"
    return "salt" if _SALT.search(words) else ""


def _basis(f: CheckedFact) -> str:
    """'base', 'salt' or '' from a fact's own words (the base's words win: "the hydrochloride, equivalent to 90 mg
    base" is a base dose when 90 mg is the dose; an equivalent of another amount is read first, by `_equivalent`)."""
    words = f"{f.fact.value} {f.fact.note} {f.fact.quote}"
    if _BASE.search(words):
        return "base"
    if _SALT.search(words):
        return "salt"
    return ""


def _equivalent(f: CheckedFact | None, dose: float, unit: str) -> tuple[float, str] | None:
    """An "equivalent to N" in a fact's words that names another amount than the dose: (N for the whole dose, in the
    dose's unit; the basis N is of, "base" or "salt"). N is per the amount written before it when there is one ("two
    tablets of 500 mg <salt> (each equivalent to 390 mg <base>)" with a 1000 mg dose: 780). The words after N say whose
    it is ("390 mg metformin" the base's, "110 mg hydrochloride" the salt's); naming neither, the base's (a label's
    "equivalent to" gives the active moiety). None when N is the dose itself (that form's dose, read by `_basis`) or
    the two amounts are no salt and its base (a ratio outside `_SALT_PER_BASE`)."""
    if f is None or unit not in _MG:
        return None
    for words in (f.fact.value, f.fact.note, f.fact.quote):
        m = _EQUIVALENT.search(words or "")
        if m is None:
            continue
        n = float(m.group(1)) * _MG[m.group(2).lower()] / _MG[unit]
        before = list(_BEFORE.finditer(words[:m.start()]))
        per = float(before[-1].group(1)) * _MG[before[-1].group(2).lower()] / _MG[unit] if before else dose
        if not per or abs(n - per) <= 1e-6 * max(per, 1.0):
            return None
        after = m.group(3)
        of = "salt" if _SALT.search(after) and not re.search(r"(?i)free\s+base|\bbase\b", after) else "base"
        low, high = _SALT_PER_BASE
        if not low < (per / n if of == "base" else n / per) <= high:
            return None
        return n * dose / per, of
    return None


class SlotMw(BaseModel):
    """The free base's molecular weight a person accepted in the slot review (T17): the value the CPF will hold (T69)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float                     # g/mol
    by: str = ""                     # who chose it
    source: Chip | None = None       # the client's file it was read from (None: a public source)


def _chips(*facts: CheckedFact | None) -> tuple[Chip, ...]:
    return tuple(f.chip for f in facts if f is not None and f.chip)


def dose_card(facts: Sequence[CheckedFact], *, chosen: Mapping[str, str] | None = None,
              slot_mw: SlotMw | None = None) -> tuple[DoseCard | None, list[Problem]]:
    """The dose in both bases and the problems; None when the delivery states no dose. `chosen`: a person's decision
    `dose-basis` (its row: chosen "salt" or "base", by, reason), which sets the basis over the files' words. `slot_mw`:
    the free base's MW accepted in the slot review, which the CPF will hold: it is the base's on the card (T69)."""
    ok = [f for f in facts if f.ok]
    dose = next((f for f in ok if f.fact.field == "study.dose" and f.number), None) or next(
        (f for f in ok if f.fact.field == "product.strength" and f.number), None)
    if dose is None:
        return None, []
    stated = next((f for f in ok if f.fact.field == "substance.dose_basis"), None)
    salt = next((f for f in ok if f.fact.field == "substance.salt" and _SALT.search(f.fact.value)
                 and not _BASE.search(f.fact.value)), None)
    # T84: the dose's unit as the fact states it (its unit, else its own words: "0.1 g"), never "mg" by default; a mass
    # is in mg on the card (0.1 g is 100 mg), a dose per kg stays as written; no unit stated: no amount (said below)
    unit = dose_unit(dose.fact.unit, dose.fact.value).lower().replace("μ", "µ")
    mg = dose.number * _MG[unit] if unit in _MG else dose.number  # type: ignore[operator]
    if unit in _MG:
        unit = "mg"
    # "500 mg <salt> (equivalent to 390 mg <base>)": the written dose is the other form's (T25)
    equivalent = _equivalent(stated, mg, unit) or _equivalent(dose, mg, unit)  # type: ignore[arg-type]
    stated_base = stated_salt = None
    if equivalent is not None:
        n, of = equivalent
        basis = "salt" if of == "base" else "base"
        stated_base, stated_salt = (n, None) if of == "base" else (None, n)
    else:
        basis = (_basis(stated) if stated else "") or _basis(dose)
    by = reason = ""
    read = basis
    if chosen and chosen.get("chosen") in ("salt", "base"):
        basis, by, reason = chosen["chosen"], chosen.get("by", "") or "a person", chosen.get("reason", "")
    mws = [f for f in ok if f.fact.field == "substance.mw" and f.number]
    mw_salt = next((f for f in mws if _form(f) == "salt"), None)
    # the base's: one said to be, else one said to be neither (a compound's molecular weight is the molecule's)
    mw_base = next((f for f in mws if _form(f) == "base"), None) or next((f for f in mws if not _form(f)), None)
    base_mw = mw_base.number if mw_base else None
    base_words, base_from, counterion = (mw_base.fact.value if mw_base else ""), "", ""
    if slot_mw is not None:
        # T69: the CPF's free-base MW is the base's; a molecular weight the files state with no form word that is this
        # base plus a known counterion is the salt's (165.62 = 129.16 + 36.461, the hydrochloride)
        mw_base, base_mw, base_words = None, slot_mw.value, f"{slot_mw.value:g}"
        base_from = " (MW(base): the slot review's" + (f", chosen by {slot_mw.by})" if slot_mw.by else ")")
        if mw_salt is None:
            mw_salt = next((f for f in mws if not _form(f) and salt_of(f.number, base_mw)), None)  # type: ignore[arg-type]
            counterion = salt_of(mw_salt.number, base_mw) or "" if mw_salt else ""  # type: ignore[arg-type]
    problems: list[Problem] = []
    written = f"{dose.fact.value} {dose.fact.unit}".strip()
    slot = (slot_mw.source,) if slot_mw is not None and slot_mw.source else ()
    if not unit:
        # T84: a dose whose unit neither the fact nor its words state has no amount in mg, never one taken as mg
        problems.append(Problem(code="DOSE_UNIT_NOT_STATED", severity="error", where=dose.chip, message=(
            f"the dose {written} states no one unit: its amount in mg (what PK-Sim is given) is not known and is not taken "
            "as mg; read the unit in the file, or ask the client")))
        return DoseCard(
            dose_written=written, basis=basis or "unknown", salt=salt.fact.value if salt else "",  # type: ignore[arg-type]
            mw_base=base_mw, mw_salt=mw_salt.number if mw_salt else None, rule="the dose's unit is not stated",
            sources=_chips(dose, stated, salt, mw_base, mw_salt) + slot, basis_by=by, basis_reason=reason,
            basis_read=read or "unknown"), problems  # type: ignore[arg-type]
    as_base = as_salt = None
    factor = None
    rule = ""
    whose = f"; the basis chosen by {by}" if by else ""
    if base_mw and mw_salt:
        if mw_salt.number <= base_mw:  # type: ignore[operator]
            problems.append(Problem(code="SALT_MW_NOT_HEAVIER", severity="error", where=mw_salt.chip, message=(
                f"the salt's molecular weight ({mw_salt.fact.value}) is not above the base's ({base_words}): "
                "the two are swapped, or one is of another form; the dose is not converted")))
        else:
            factor = base_mw / mw_salt.number  # type: ignore[operator]
    if basis == "salt":
        as_salt = mg
        if factor:
            as_base = round(mg * factor, 4)  # type: ignore[operator]
            rule = (f"{written} of the salt × MW(base) {base_mw:g} / MW(salt) {mw_salt.number:g} "  # type: ignore[union-attr]
                    f"= {as_base:g} mg of the free base{base_from}")
            if counterion:
                rule += f"; MW(salt) {mw_salt.number:g} is the base's plus the {counterion}"  # type: ignore[union-attr]
            if stated_base is not None:
                rule += f" (the line states: equivalent to {stated_base:g} mg of the free base)"
                if abs(as_base - stated_base) > _EQUIVALENT_TOLERANCE * stated_base:
                    problems.append(Problem(code="DOSE_EQUIVALENT_DIFFERS", where=dose.chip, message=(
                        f"the dose {written} of the salt is {as_base:g} mg of the free base by the molecular weights, but "
                        f"the line states it is equivalent to {stated_base:g} mg: check the molecular weights and the "
                        "dose, or ask the client")))
        elif stated_base is not None:
            as_base = stated_base
            rule = f"{written} of the salt, equivalent to {stated_base:g} mg of the free base as the line states it"
        else:
            problems.append(Problem(code="DOSE_BASIS_NEEDS_MW", where=dose.chip, message=(
                f"the dose {written} is the salt's, but the {'base' if not base_mw else 'salt'}'s molecular weight is "
                "not given: PK-Sim's dose must be the free base's (dose × MW base / MW salt); ask for both molecular "
                "weights")))
    elif basis == "base":
        as_base = mg
        if factor:
            as_salt = round(mg / factor, 4)  # type: ignore[operator]
            rule = f"{written} of the free base; as the salt × MW(salt) / MW(base) = {as_salt:g} mg{base_from}"
        elif stated_salt is not None:
            as_salt = stated_salt
            rule = f"{written} of the free base, equivalent to {stated_salt:g} mg of the salt as the line states it"
    elif salt is not None:
        problems.append(Problem(code="DOSE_BASIS_UNKNOWN", where=dose.chip, message=(
            f"the drug is given as a salt ({salt.fact.value}), but nothing says whether the dose {written} is the salt's "
            "or the free base's: PK-Sim's dose must be the base's; ask which")))
    elif mw_salt is None:
        # no salt form is stated anywhere: the dose is the molecule's own
        as_base = mg
        rule = f"no salt form is stated: {written} is the molecule's dose"
    molar = round(as_base / base_mw * 1000.0, 4) if as_base is not None and base_mw else None
    return DoseCard(
        dose_written=written, basis=basis or "unknown", salt=salt.fact.value if salt else "",  # type: ignore[arg-type]
        mw_base=base_mw, mw_salt=mw_salt.number if mw_salt else None,
        dose_as_base_mg=as_base, dose_as_salt_mg=as_salt, molar_dose_umol=molar, rule=rule + whose,
        sources=_chips(dose, stated, salt, mw_base, mw_salt) + slot, stated_base_mg=stated_base, stated_salt_mg=stated_salt,
        basis_by=by, basis_reason=reason, basis_read=read or "unknown"), problems


def _salt_in_play(card: DoseCard) -> bool:
    """A salt form, a salt's molecular weight, a salt dose or an equivalent amount: what PK-Sim is given rests on the
    dose's basis."""
    return bool(card.salt or card.mw_salt is not None or "salt" in (card.basis, card.basis_read)
                or card.stated_base_mg is not None or card.stated_salt_mg is not None)


def base_ratio(card: DoseCard | None) -> float | None:
    """The free base's amount per amount of the salt when the card converts a salt's dose (MW(base) / MW(salt), or the
    line's own equivalent): an arm's or a study's other amount of the salt is given to PK-Sim times it. None otherwise."""
    if card is None or card.basis != "salt" or not card.dose_as_base_mg or not card.dose_as_salt_mg:
        return None
    return card.dose_as_base_mg / card.dose_as_salt_mg


def held_back(card: DoseCard | None) -> str:
    """Why a dose as written is not sent (T69): a salt is in play, the dose is not the free base's, and no free-base
    amount can be worked out for it. PK-Sim models the free base, so a salt's mass sent as written overdoses the model
    (T66: 500 mg of metformin hydrochloride beside the base's MW, +28 %). "" when the dose can be sent, as written (the
    base's, or no salt in play) or converted."""
    if card is None or card.basis == "base" or not _salt_in_play(card) or base_ratio(card) is not None:
        return ""
    if card.basis == "salt":
        missing = "the salt's and the free base's" if card.mw_base is None and card.mw_salt is None else (
            "the free base's" if card.mw_base is None else "the salt's")
        return (f"the dose {card.dose_written} is the salt's and {missing} molecular weight is not known, so its free base "
                "amount (what PK-Sim is given) cannot be worked out; not sent as written. Accept the free base's molecular "
                "weight in the slot review, or ask the client for both molecular weights; if the dose is the free "
                "base's, set the dose basis to it")
    return (f"nothing says whether the dose {card.dose_written} is the salt's or the free base's, and PK-Sim is given the "
            "free base's; not sent as written. Decide the dose basis")


def basis_decision(card: DoseCard | None) -> RoomDecision | None:
    """The room's decision on the dose's basis, while a salt is in play (a salt form, a salt's molecular weight, a salt
    dose or an equivalent amount): what PK-Sim is given rests on it, so a person confirms or corrects code's reading
    (T25). None when no salt is in play: the dose is the molecule's."""
    if card is None or not _salt_in_play(card):
        return None
    form = card.salt or "the salt"
    read = {"salt": "the files write it as the salt's", "base": "the files write it as the free base's"}
    # code's own reading, never the person's choice: the suggestion and its reason say what the files say
    why = (read[card.basis_read] + (f" ({card.rule})" if card.rule and not card.basis_by else "")
           if card.basis_read in read else "nothing in the files says which: check the label, or ask the client")
    return RoomDecision(
        id=DECISION, title="Dose basis: the salt's or the free base's",
        question=(f"Is the dose as written, {card.dose_written}, the amount of {form} or of the free base? PK-Sim models the "
                  "free base, so a salt's dose is converted to the base's before the send."),
        options=(Option(id="salt", label=f"The salt's ({form})", detail="converted to the free base by the molecular weights"),
                 Option(id="base", label="The free base's", detail="given to PK-Sim as written")),
        suggested=card.basis_read if card.basis_read in read else "base", why=why, evidence=card.sources[:3])


__all__ = ["DECISION", "SlotMw", "base_ratio", "basis_decision", "dose_card", "held_back"]
