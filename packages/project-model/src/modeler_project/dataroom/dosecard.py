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

T85 (one fact store, spec 2026-12-10 §5.6): the card is the one reading of the dose. The slot agents' dose is this card's
on the same frozen facts (`modeler_agents.slots.compound.dose_candidates`) and their molecular weights are read by
`mw_forms`, so the room and the slots cannot hold two different free-base doses (T66: 389.93 mg in the slots, none in the
room). Every conversion goes through `identity.to_base` (and its inverse `to_salt`): no second formula. The slot agents'
rule (owner, 2026-12-08, T14) holds here too: two different molecular weights of one form leave the pair to a person,
never the first one found. N-01 (owner, 2026-12-11): with the free base's MW a person accepted, a stated MW that is it
plus a known counterion is the salt's whatever words the reading put beside it, and a salt dose held back is never
advised out by "set the basis to the free base" (that sends the salt's mass as the base's, the T69 overdose).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from modeler_project.dataroom.administration import dose_unit
from modeler_project.dataroom.model import CheckedFact, Chip, DoseCard, Option, Problem, RoomDecision
from modeler_project.identity import SALT_PER_BASE, mw_agrees, salt_of, to_base, to_salt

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


def mw_forms(facts: Sequence[CheckedFact], *, base: float | None = None) -> list[tuple[CheckedFact, str]]:
    """Each molecular weight the facts state (`substance.mw`, read as a number) with its form, 'salt', 'base' or '' (no
    word says), as the card and the slot agents read it (T85): by its own words (`_form`); one whose words say no form and
    that is another stated molecular weight plus a known counterion is the salt's (`identity.salt_of`, T25/T69: "165.62"
    beside "129.16" is the hydrochloride's). `base`: the free base's MW a person accepted (the slot review's, T69); a stated
    one that is it plus a known counterion is the salt's, whatever words the reading put beside it (N-01: the line's other
    form's words, "(free base)", read with the salt's number)."""
    mws = [f for f in facts if f.ok and f.fact.field == "substance.mw" and f.number]
    worded = [(f, _form(f)) for f in mws]
    others = [f.number for f, form in worded if form != "salt"]
    out = []
    for f, form in worded:
        by_base = bool(base and form != "salt" and salt_of(f.number, base))  # type: ignore[arg-type]
        by_other = not form and any(r != f.number and salt_of(f.number, r) for r in others)  # type: ignore[arg-type]
        if by_base or by_other:
            form = "salt"
        out.append((f, form))
    return out


def distinct_mws(group: Sequence[CheckedFact]) -> list[CheckedFact]:
    """One fact per molecular weight: values within rounding (`identity.mw_agrees`, 0.2 %) are one value written twice."""
    out: list[CheckedFact] = []
    for f in group:
        if not any(mw_agrees(f.number, g.number) for g in out):  # type: ignore[arg-type]
            out.append(f)
    return out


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
    problems: list[Problem] = []
    # T69: with the slot review's free-base MW (the CPF's), that is the base's; a stated MW that is it plus a known
    # counterion is the salt's (165.62 = 129.16 + 36.461, the hydrochloride), whatever words beside it (N-01)
    forms = mw_forms(ok, base=slot_mw.value if slot_mw is not None else None)
    salts = distinct_mws([f for f, form in forms if form == "salt"])
    # the base's: those said to be, else those said to be neither (a compound's molecular weight is the molecule's)
    bases = [] if slot_mw is not None else distinct_mws([f for f, form in forms if form == "base"]
                                                       or [f for f, form in forms if not form])
    if slot_mw is not None and len(salts) > 1:
        fit = [f for f in salts if salt_of(f.number, slot_mw.value)]  # type: ignore[arg-type]
        salts = fit if len(fit) == 1 else salts
    # two different molecular weights of one form: the pair is a person's, never the first one found (T14's rule)
    for which, group in (("salt", salts), ("free base", bases)):
        if len(group) > 1 and (salts or bases and "salt" in (basis, read)):
            problems.append(Problem(code="DOSE_MW_PAIRS", where=group[0].chip, message=(
                f"the files state more than one molecular weight of the {which} ("
                + ", ".join(f"{f.fact.value} {f.fact.unit}".strip() for f in group) + "): which one converts the dose "
                "is a person's to say, so the dose is not converted; check the files, accept the free base's molecular "
                "weight in the slot review, or ask the client")))
    mw_salt = salts[0] if len(salts) == 1 else None
    mw_base = bases[0] if len(bases) == 1 else None
    base_mw = mw_base.number if mw_base else None
    base_words, base_from = (mw_base.fact.value if mw_base else ""), ""
    if slot_mw is not None:
        base_mw, base_words = slot_mw.value, f"{slot_mw.value:g}"
        base_from = " (MW(base): the slot review's" + (f", chosen by {slot_mw.by})" if slot_mw.by else ")")
    elif base_mw is None and mw_salt is not None and not bases:
        # the salt's MW alone, its own words naming its counterions ("hydrochloride", as code reads the form, T76): the
        # free base's is the salt's minus them (the slot agents' rule, owner 2026-12-08, T14); a counterion not read here
        # leaves it not known, never guessed
        # (a late import: code_readers imports this module)
        from modeler_project.dataroom.code_readers import base_mw as base_of_salt

        if (got := base_of_salt(mw_salt.number, mw_salt.fact.note)) is not None:  # type: ignore[arg-type]
            base_mw, base_words = got[0], f"{got[0]:g}"
            base_from = f" (MW(base): the salt's minus its counterions, {got[1]} = {got[0]:g})"
    # a salt's MW its own words do not call the salt's: the counterion that makes it the base's salt, said in the rule
    counterion = (salt_of(mw_salt.number, base_mw) or "" if mw_salt is not None and base_mw  # type: ignore[arg-type]
                  and _form(mw_salt) != "salt" else "")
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
    paired = False
    rule = ""
    whose = f"; the basis chosen by {by}" if by else ""
    if base_mw and mw_salt:
        # the pair is a salt and its base only within `identity.SALT_PER_BASE` (`to_base` says so by giving none)
        if to_base(1.0, mw_base=base_mw, mw_salt=mw_salt.number) is None:  # type: ignore[arg-type]
            problems.append(Problem(code="SALT_MW_NOT_HEAVIER", severity="error", where=mw_salt.chip, message=(
                f"the salt's molecular weight ({mw_salt.fact.value}) is not that of a salt of the base's ({base_words}): "
                "not above it, or more than five times it; the two are swapped, or one is of another form; the dose is "
                "not converted")))
        else:
            paired = True
    if basis == "salt":
        as_salt = mg
        if paired:
            as_base = round(to_base(mg, mw_base=base_mw, mw_salt=mw_salt.number), 4)  # type: ignore[arg-type,operator]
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
        elif not any(p.code == "DOSE_MW_PAIRS" for p in problems):        # two of one form: said once, above
            problems.append(Problem(code="DOSE_BASIS_NEEDS_MW", where=dose.chip, message=(
                f"the dose {written} is the salt's, but the {'base' if not base_mw else 'salt'}'s molecular weight is "
                "not given: PK-Sim's dose must be the free base's (dose × MW base / MW salt); ask for both molecular "
                "weights")))
    elif basis == "base":
        as_base = mg
        if paired:
            as_salt = round(to_salt(mg, mw_base=base_mw, mw_salt=mw_salt.number), 4)  # type: ignore[arg-type,operator]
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
    # the card's own pair, its free-base amount for its salt amount (the molecular weights' factor, or the line's stated
    # equivalent), through the one salt rule (T85)
    return to_base(1.0, mw_base=card.dose_as_base_mg, mw_salt=card.dose_as_salt_mg)


def held_back(card: DoseCard | None) -> str:
    """Why a dose as written is not sent (T69): a salt is in play, the dose is not the free base's, and no free-base
    amount can be worked out for it. PK-Sim models the free base, so a salt's mass sent as written overdoses the model
    (T66: 500 mg of metformin hydrochloride beside the base's MW, +28 %). "" when the dose can be sent, as written (the
    base's, or no salt in play) or converted."""
    if card is None or card.basis == "base" or not _salt_in_play(card) or base_ratio(card) is not None:
        return ""
    if card.basis == "salt":
        # N-01 (owner, 2026-12-11): what is missing, and the ways to get it; never "set the basis to the free base", which
        # sends the salt's mass as the base's (the overdose this guard stops)
        if card.mw_base is None and card.mw_salt is None:
            missing = "the salt's and the free base's molecular weights are"
            ask = "Accept the free base's molecular weight in the slot review, and ask the client for the salt's"
        elif card.mw_base is None:
            missing = "the free base's molecular weight is"
            ask = "Accept the free base's molecular weight in the slot review, or ask the client for it"
        elif card.mw_salt is None:
            missing, ask = "the salt's molecular weight is", "Ask the client for the salt's molecular weight"
        else:
            missing = "one pair of the salt's and the free base's molecular weights is"
            ask = "Check the molecular weights the card names, or ask the client"
        return (f"the dose {card.dose_written} is the salt's and {missing} not known, so its free base amount (what PK-Sim "
                f"is given) cannot be worked out; not sent as written. {ask}")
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
                 Option(id="base", label="The free base's", detail="given to PK-Sim as written" + (
                     f": {card.dose_written} as the free base's, though the files write it as the salt's"
                     if card.basis_read == "salt" else ""))),
        suggested=card.basis_read if card.basis_read in read else "base", why=why, evidence=card.sources[:3])


__all__ = ["DECISION", "SlotMw", "base_ratio", "basis_decision", "distinct_mws", "dose_card", "held_back", "mw_forms"]
