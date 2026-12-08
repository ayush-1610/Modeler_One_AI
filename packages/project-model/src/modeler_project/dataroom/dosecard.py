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

from modeler_project.dataroom.model import CheckedFact, Chip, DoseCard, Option, Problem, RoomDecision
from modeler_project.identity import SALT_PER_BASE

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


def _chips(*facts: CheckedFact | None) -> tuple[Chip, ...]:
    return tuple(f.chip for f in facts if f is not None and f.chip)


def dose_card(facts: Sequence[CheckedFact], *, chosen: Mapping[str, str] | None = None) -> tuple[DoseCard | None, list[Problem]]:
    """The dose in both bases and the problems; None when the delivery states no dose. `chosen`: a person's decision
    `dose-basis` (its row: chosen "salt" or "base", by, reason), which sets the basis over the files' words."""
    ok = [f for f in facts if f.ok]
    dose = next((f for f in ok if f.fact.field == "study.dose" and f.number), None) or next(
        (f for f in ok if f.fact.field == "product.strength" and f.number), None)
    if dose is None:
        return None, []
    stated = next((f for f in ok if f.fact.field == "substance.dose_basis"), None)
    salt = next((f for f in ok if f.fact.field == "substance.salt" and _SALT.search(f.fact.value)
                 and not _BASE.search(f.fact.value)), None)
    mg = dose.number
    # "500 mg <salt> (equivalent to 390 mg <base>)": the written dose is the other form's (T25)
    unit = (dose.fact.unit or "mg").strip().lower().replace("μ", "µ")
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
    problems: list[Problem] = []
    written = f"{dose.fact.value} {dose.fact.unit}".strip()
    as_base = as_salt = None
    factor = None
    rule = ""
    whose = f"; the basis chosen by {by}" if by else ""
    if mw_base and mw_salt:
        if mw_salt.number <= mw_base.number:  # type: ignore[operator]
            problems.append(Problem(code="SALT_MW_NOT_HEAVIER", severity="error", where=mw_salt.chip, message=(
                f"the salt's molecular weight ({mw_salt.fact.value}) is not above the base's ({mw_base.fact.value}): "
                "the two are swapped, or one is of another form; the dose is not converted")))
        else:
            factor = mw_base.number / mw_salt.number  # type: ignore[operator]
    if basis == "salt":
        as_salt = mg
        if factor:
            as_base = round(mg * factor, 4)  # type: ignore[operator]
            rule = (f"{written} of the salt × MW(base) {mw_base.number:g} / MW(salt) {mw_salt.number:g} "  # type: ignore[union-attr]
                    f"= {as_base:g} mg of the free base")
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
                f"the dose {written} is the salt's, but the {'base' if not mw_base else 'salt'}'s molecular weight is "
                "not given: PK-Sim's dose must be the free base's (dose × MW base / MW salt); ask for both molecular "
                "weights")))
    elif basis == "base":
        as_base = mg
        if factor:
            as_salt = round(mg / factor, 4)  # type: ignore[operator]
            rule = f"{written} of the free base; as the salt × MW(salt) / MW(base) = {as_salt:g} mg"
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
    molar = round(as_base / mw_base.number * 1000.0, 4) if as_base is not None and mw_base and mw_base.number else None
    return DoseCard(
        dose_written=written, basis=basis or "unknown", salt=salt.fact.value if salt else "",  # type: ignore[arg-type]
        mw_base=mw_base.number if mw_base else None, mw_salt=mw_salt.number if mw_salt else None,
        dose_as_base_mg=as_base, dose_as_salt_mg=as_salt, molar_dose_umol=molar, rule=rule + whose,
        sources=_chips(dose, stated, salt, mw_base, mw_salt), stated_base_mg=stated_base, stated_salt_mg=stated_salt,
        basis_by=by, basis_reason=reason, basis_read=read or "unknown"), problems


def basis_decision(card: DoseCard | None) -> RoomDecision | None:
    """The room's decision on the dose's basis, while a salt is in play (a salt form, a salt's molecular weight, a salt
    dose or an equivalent amount): what PK-Sim is given rests on it, so a person confirms or corrects code's reading
    (T25). None when no salt is in play: the dose is the molecule's."""
    if card is None or not (card.salt or card.mw_salt is not None or "salt" in (card.basis, card.basis_read)
                            or card.stated_base_mg is not None or card.stated_salt_mg is not None):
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


__all__ = ["DECISION", "basis_decision", "dose_card"]
