"""How each arm of a study was given, read from the arm's own words: its route, an infusion's duration, an oral
liquid's dosage form and the arm's own dose (validation set 2026-11-28, FINDINGS G1 and R4: an IV arm was shown as
oral and could not be sent, an oral syrup had no release input, and a study's one dose went to every arm).

What an arm says comes first: its treatment as the data write it (a CDISC EX treatment is "MIDAZOLAM 1 mg
INTRAVENOUS INJECTION"), the meaning its definition gives ("A = 0.5 mg digoxin IV over 5 min") and its product's
name and dosage form. The study's own route fact decides only an arm that says neither, and only when it names one
route. Two products given together ("ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP") are read for the
part that names the modelled drug.

Never a guess: an IV arm with no stated duration and no "bolus" has no infusion time (the person gives it); an oral
arm that names neither a liquid nor a solid form has no form here (the send then needs the product's dissolution, as
before); a route the words do not settle is "" with why.

The routes and forms are the study record's (`pbpk_domain.campaign.split.Route` and `FormulationKind`): "iv_infusion",
"iv_bolus", "oral"; "solution", "suspension", "ir_tablet", "ir_capsule". An oral solution or suspension is simulated as
PK-Sim's Dissolved formulation (`campaign.round_build`), so it needs no release input.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from modeler_project.dataroom.model import Arm, Value

_OTHER = re.compile(r"(?i)\bsubcutaneous(?:ly)?\b|\bs\.\s?c\.(?=\W|$)|\bintramuscular(?:ly)?\b|\bi\.\s?m\.(?=\W|$)|"
                    r"\binhal\w*|\btransdermal\b|\btopical\b|\brectal\b|\bsublingual\b|\bbuccal\b|\bnasal\b")
_IV = re.compile(r"(?i)\bintravenous(?:ly)?\b|\bi\.\s?v\.(?=\W|$)|\biv\b|\binfus(?:ion|ions|ed)\b|\bbolus\b")
# an injection is IV only when no other parenteral route is named ("subcutaneous injection" is not)
_INJECTION = re.compile(r"(?i)\binjection\b|\binjected\b")
_ORAL = re.compile(r"(?i)\boral(?:ly)?\b|\bper\s*os\b|\bp\.\s?o\.(?=\W|$)|\bpo\b|by mouth|\bswallow\w*|\btablets?\b|"
                   r"\bcapsules?\b|\bsyrup\b|\belixir\b|\bdrinking solution\b|\boral liquid\b")
_BOLUS = re.compile(r"(?i)\bbolus\b|\bi\.?v\.?\s+push\b|\bpush\b")
_UNIT = r"(min|mins|minutes?|h|hrs?|hours?)"
_NUMBER = r"(\d+(?:[.,]\d+)?)"
# "infused over 2 h", "IV injection over 2 minutes", "intravenous infusion lasting 30 min", "given i.v. over 5 min"
_DURATION_AFTER_WORD = re.compile(rf"(?i)(?:infus\w*|inject\w*|intravenous\w*|\biv\b|i\.\s?v\.|administered|given)"
                                  rf"[^.;]{{0,40}}?\b(?:over|during|lasting|in)\s+(?:about\s+|approximately\s+|~\s*)?"
                                  rf"{_NUMBER}\s*[- ]?{_UNIT}\b")
# "a 2-h infusion", "30 minute IV infusion", "5-min injection"
_DURATION_BEFORE_WORD = re.compile(rf"(?i)\b{_NUMBER}\s*[- ]?{_UNIT}[- ](?:(?:iv|i\.v\.|intravenous)\s+)?"
                                   r"(?:infusion|injection)\b")
_SUSPENSION = re.compile(r"(?i)\bsuspensions?\b")
_SOLUTION = re.compile(r"(?i)\bsyrup\b|\belixir\b|\b(?:oral|drinking)\s+solutions?\b|\boral liquid\b|\bsolutions?\b")
_CAPSULE = re.compile(r"(?i)\bcapsules?\b")
_TABLET = re.compile(r"(?i)\btablets?\b")
# a dose: "3 mg", "0.5 mg", "250 µg", "2 mg/kg"; never a strength per volume ("0.25 mg/mL") or one unit of several
# ("2 x 0.25 mg": the number before "x" counts the units, the dose is written apart)
_DOSE = re.compile(r"(?i)(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(mg/kg|µg/kg|μg/kg|mcg/kg|mg|µg|μg|mcg|g)\b(?!\s*/\s*(?:m?l)\b)")
_UNITS_OF = re.compile(r"(?i)\d+\s*[x×]\s*$")


NO_ROUTE = "no file states the route"


@dataclass(frozen=True)
class Administration:
    """How one arm was given, as its words say: route ("iv_infusion", "iv_bolus", "oral", "iv" when the duration is not
    given, "other", "" when the words do not settle it), the infusion's minutes, an oral form, and why (when unset)."""

    route: str
    infusion_min: float | None = None
    form: str = ""
    words: str = ""            # the words that decided the route, as written
    why: str = ""


def drug_part(text: str, drugs: Iterable[str]) -> str:
    """The part of a treatment that names the modelled drug: "A + B" is read part by part; all of it when no part, or
    every part, names it."""
    parts = [p.strip() for p in re.split(r"\s\+\s", text) if p.strip()]
    names = [d.lower() for d in drugs if d and d.strip()]
    if len(parts) < 2 or not names:
        return text
    mine = [p for p in parts if any(n in p.lower() for n in names)]
    return " + ".join(mine) if mine and len(mine) < len(parts) else text


def route_of(text: str) -> str:
    """"iv", "oral", "other", "both" (IV and oral words) or "" (neither) from words."""
    other = bool(_OTHER.search(text))
    iv = bool(_IV.search(text)) or (not other and bool(_INJECTION.search(text)))
    oral = bool(_ORAL.search(text))
    if other and not (iv or oral):
        return "other"
    if iv and oral:
        return "both"
    return "iv" if iv else "oral" if oral else ""


def infusion_minutes(text: str) -> float | None:
    """An IV dose's stated duration in minutes ("over 2 h" is 120), or None."""
    m = _DURATION_AFTER_WORD.search(text) or _DURATION_BEFORE_WORD.search(text)
    if m is None:
        return None
    number = float(m.group(1).replace(",", "."))
    minutes = number if m.group(2).lower().startswith("m") else number * 60
    return minutes if minutes > 0 else None


def oral_form(texts: Sequence[str]) -> str:
    """An oral arm's dosage form from its words: "solution", "suspension", "ir_capsule", "ir_tablet", or "" when the words
    name none, or name a liquid and a solid both (then the dissolution decides, as before)."""
    joined = " ".join(texts)
    liquid = "suspension" if _SUSPENSION.search(joined) else "solution" if _SOLUTION.search(joined) else ""
    solid = "ir_capsule" if _CAPSULE.search(joined) else "ir_tablet" if _TABLET.search(joined) else ""
    if liquid and solid:
        return ""
    return liquid or solid


def arm_dose(text: str, drugs: Iterable[str] = ()) -> tuple[float, str, str] | None:
    """The dose an arm's own words state, in the part naming the drug: (number, unit, as written), or None."""
    part = drug_part(text, drugs)
    for m in _DOSE.finditer(part):
        if _UNITS_OF.search(part[:m.start()]):
            continue
        unit = m.group(2).replace("μ", "µ").replace("mcg", "µg")
        return float(m.group(1).replace(",", ".")), unit, m.group(0)
    return None


def administration(arm_texts: Sequence[str], *, study_route: str = "", study_texts: Sequence[str] = (),
                   drugs: Iterable[str] = ()) -> Administration:
    """How an arm was given. `arm_texts`: its treatment, meaning, product name and dosage form; `study_route`: the study's
    route fact as written ("" when none); `study_texts`: the study's other dosing words (its dose and regimen facts),
    read for an IV arm's duration only."""
    drugs = list(drugs)
    own = " ; ".join(drug_part(t, drugs) for t in arm_texts if t)
    route = route_of(own)
    words = own
    study = route_of(study_route) if study_route else ""
    if route in ("iv", "oral", "other") and study in ("iv", "oral", "other") and study != route:
        # the files disagree (an arm's tablet, a study "intravenous"): never one picked for the other
        return Administration(route="", why=f"the arm's words ({own!r}) and the study's route ({study_route!r}) name "
                                            "different routes: say which this arm was given by")
    if route in ("", "both") and study_route:
        if study in ("iv", "oral", "other"):
            route, words = study, study_route
        elif route == "":
            return Administration(route="", why=f"the study's route {study_route!r} names more than one route and the "
                                                 "arm's own words name none: say which this arm is")
    if route == "both":
        return Administration(route="", why=f"the arm's words {own!r} name both an IV and an oral route: say which")
    if route == "":
        return Administration(route="", why=NO_ROUTE)
    if route == "other":
        return Administration(route="other", words=words,
                              why=f"the route is {words!r}: only IV and oral doses are simulated")
    if route == "oral":
        return Administration(route="oral", form=oral_form([own]), words=words)
    minutes = infusion_minutes(own) or infusion_minutes(study_route) or next(
        (m for t in study_texts if (m := infusion_minutes(t))), None)
    if minutes is not None:
        return Administration(route="iv_infusion", infusion_min=round(minutes, 4), words=words)
    if _BOLUS.search(own) or _BOLUS.search(study_route):
        return Administration(route="iv_bolus", words=words)
    return Administration(route="iv", words=words, why="an IV dose with no stated duration and no \"bolus\": give the "
                                                       "infusion time (or say it is a bolus)")


ROUTE_LABEL = {"oral": "Oral", "iv_infusion": "Intravenous infusion", "iv_bolus": "Intravenous bolus",
               "iv": "Intravenous (duration not stated)", "other": "Other (not simulated)"}
FORM_LABEL = {"solution": "solution", "suspension": "suspension", "ir_tablet": "tablet", "ir_capsule": "capsule"}


# --- an arm as the room holds it ----------------------------------------------------------------------------------------

#: an IV arm's infusion time as a person enters it in the room (`Inputs.entered`, `/dataroom/entered`): minutes, or the
#: word "bolus"
INFUSION_LABEL = "Infusion time"


def infusion_key(study_id: str, treatment: str) -> str:
    """The room's input name for an arm's infusion time (the entered-value API's key pattern: letters, digits, "_.:-[] ")."""
    def safe(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9_.\- ]+", "_", text).strip()[:50] or "arm"
    return f"infusion_time:{safe(study_id)}:{safe(treatment)}"


def _about(key: str, product: str) -> bool:
    from modeler_project.dataroom.invitro import named_in

    subject = key.split("[", 1)[1].rstrip("]") if "[" in key else ""
    return not subject or named_in(subject, [product]) == product or named_in(product, [subject]) == subject


def product_words(products: Sequence[Value], product: str) -> list[str]:
    """What the files name a product (its name and dosage form facts), as written."""
    if not product:
        return []
    return [v.as_written for v in products if v.as_written and v.key.split("[")[0] in ("product.dosage_form", "product.name")
            and "[" in v.key and _about(v.key, product)]


def arm_administration(arm: Arm, *, facts: Sequence[Value], products: Sequence[Value], analyte: str = "") -> Administration:
    """How an arm was given, from its treatment, its meaning, its product and that product's name and dosage form; the
    study's route, dose and regimen facts as the fallbacks `administration` allows."""
    texts = [arm.treatment, arm.meaning, arm.product, *product_words(products, arm.product)]
    route = next((v for v in facts if v.key.split("[")[0] == "study.route" or v.key.startswith("study.route")), None)
    others = [v.as_written for v in facts if v.key.split("[")[0].startswith(("study.dose", "study.regimen", "study.design"))
              and v.as_written]
    return administration(texts, study_route=route.as_written if route else "", study_texts=others,
                          drugs=[analyte] if analyte else [])


def arm_infusion(adm: Administration, entered: float | str | None) -> tuple[str, float | None, str]:
    """An IV arm's (route, minutes, why it cannot go): as its words say it, else as a person entered it ("bolus", or
    minutes)."""
    if adm.route in ("iv_infusion", "iv_bolus"):
        return adm.route, adm.infusion_min, ""
    if isinstance(entered, str) and entered.strip().lower() == "bolus":
        return "iv_bolus", None, ""
    if isinstance(entered, int | float) and entered > 0:
        return "iv_infusion", float(entered), ""
    return "", None, adm.why


# a dose's unit -> (the factor to mg, per kg body weight): the study record's dose_mg is mg (or mg/kg)
DOSE_TO_MG = {"mg": (1.0, False), "g": (1000.0, False), "µg": (0.001, False), "μg": (0.001, False), "mcg": (0.001, False),
              "ug": (0.001, False), "mg/kg": (1.0, True), "µg/kg": (0.001, True), "μg/kg": (0.001, True),
              "mcg/kg": (0.001, True)}


# what a dose with no stated unit says (T84): never taken as mg
DOSE_UNIT_NOT_STATED = "it is not taken as mg, and not sent until its unit is given: read it in the file, or ask the client"


def dose_in_mg(value: float, unit: str) -> tuple[float, bool] | None:
    """A dose in mg (or mg/kg, True), from its unit as written; None for a unit outside the table or none stated (never
    guessed, never "mg" by default: T84)."""
    got = DOSE_TO_MG.get(unit.strip().replace("μ", "µ"))
    return None if got is None else (round(value * got[0], 9), got[1])


def dose_unit(unit: str, written: str = "") -> str:
    """A dose's unit as the files state it (T84): its own unit, else the one dose unit its own words write ("0.1 g" read
    with no unit of its own is in g); "" when neither states one, or the words write two. Never "mg" by default: a dose
    of 0.1 g sent as 0.1 mg is a thousandfold error."""
    if unit.strip():
        return unit.strip().replace("μ", "µ")
    found = {m.group(2).lower().replace("μ", "µ") for m in _DOSE.finditer(written)}
    return found.pop() if len(found) == 1 else ""


# --- what else an arm was given -----------------------------------------------------------------------------------------

_NO_COMEDICATION = re.compile(r"(?i)\bno\b|\bnone\b|\bnot\s+(?:allowed|permitted)\b|\bprohibit\w*|\bwithout\b")
_DRUG_WORD = re.compile(r"[A-Za-z][A-Za-z-]{3,}")
_NOT_A_DRUG = {"oral", "tablet", "tablets", "capsule", "capsules", "syrup", "solution", "suspension", "injection", "once",
               "twice", "daily", "days", "with", "after", "before", "during", "dose", "doses", "given", "each", "intravenous",
               "infusion", "film-coated", "film", "coated", "hours", "minutes", "water", "food", "meal", "breakfast"}


def comedication(arm: Arm, *, facts: Sequence[Value], analyte: str, arms: Sequence[Arm]) -> tuple[str, str]:
    """(what else the arm was given, as written, or ""; why the send cannot say, or ""). A combined treatment's other
    parts ("ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP": the itraconazole), else a co-medication the
    study states, on the arms whose words name its drug (the others are its controls; a study's only arm has it). The
    split classes such an arm DDI: never fitted in S1-S3 (MS-01). A stated "no concomitant medication" is none."""
    drugs = [analyte] if analyte else []
    text = " + ".join(t for t in (arm.treatment, arm.meaning) if t and " + " in t)
    if text and drugs:
        mine = drug_part(text, drugs)
        others = [p.strip() for p in re.split(r"\s\+\s", text) if p.strip() and p.strip() not in mine.split(" + ")]
        if others:
            return " + ".join(dict.fromkeys(others)), ""
    stated = [v for v in facts if v.key.split("[")[0] == "study.comedication" and v.as_written
              and not _NO_COMEDICATION.search(v.as_written)]
    if not stated:
        return "", ""

    def words(a: Arm) -> str:
        return " ".join(t for t in (a.treatment, a.meaning) if t).lower()

    for v in stated:
        names = [w.lower() for w in _DRUG_WORD.findall(v.as_written) if w.lower() not in _NOT_A_DRUG
                 and (not analyte or w.lower() != analyte.lower())]
        naming = [a.treatment for a in arms if any(n in words(a) for n in names)]
        if arm.treatment in naming:
            return v.as_written, ""
        if naming:
            return "", ""            # another arm names it: this one is its control
    if len(arms) <= 1:
        return stated[0].as_written, ""
    # a co-medication the study states that no arm's words name: one arm had it (the DDI arm), the files do not say which
    return "", (f"the study states a co-medication ({stated[0].as_written!r}) and no arm's words name it: say which arm "
                "was given it (a co-medicated arm is a DDI arm, never fitted)")
