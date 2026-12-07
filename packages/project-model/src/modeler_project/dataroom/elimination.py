"""The elimination pathways the room derives from what the delivery's files state (T1b, the owner's rules of 2026-12-07;
UNVERIFIED until the SME signs them).

The files state clearances in clinical terms (CL, CL/F, renal clearance, the fraction excreted unchanged in urine, the
bioavailability); PK-Sim takes a process parameter per pathway. The derivation is proposed as one room decision with
every number and its source, and a person confirms it before the send (never applied silently):

- total clearance CL: as stated (an IV or systemic clearance), else CL/F x F when both are stated;
- renal clearance CLr: as stated, else fe x CL;
- kidney: PK-Sim's Glomerular Filtration, ``elim.renal.gfr_fraction = CLr / (fu x GFR)``, GFR assumed 120 ml/min
  (a healthy adult, as validation project 1): above 1, filtration plus tubular secretion;
- liver: PK-Sim's Total Hepatic Clearance, ``elim.hepatic.total.plasma_clearance = (CL - CLr) / body weight`` in
  ml/min/kg, the body weight the studies' mean; none when CL - CLr is not above 0.

A pathway its inputs do not support is left out and said why; with nothing derivable no decision is made (Inputs asks
for an elimination pathway, as before). Clearances are read from facts in the units of `_ML_MIN`; another unit is said,
never guessed.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from modeler_project.dataroom.model import CheckedFact, Chip, InputRow, Option, RoomDecision

DECISION = "elimination"
GFR_ML_MIN = 120.0   # assumed healthy adult GFR (the owner's rule 2026-12-07; validation project 1)

# a clearance unit -> (factor to ml/min, per kg)
_ML_MIN = {"ml/min": (1.0, False), "l/h": (1000 / 60, False), "l/hr": (1000 / 60, False), "ml/h": (1 / 60, False),
           "l/min": (1000.0, False), "ml/min/kg": (1.0, True), "l/h/kg": (1000 / 60, True), "l/hr/kg": (1000 / 60, True),
           "ml/h/kg": (1 / 60, True)}
_RENAL = re.compile(r"\brenal\b|\bCL\s*_?R\b|\bCLr\b|\bkidney", re.IGNORECASE)
_APPARENT = re.compile(r"CL\s*/\s*F\b|\bapparent\b|\boral\s+clearance\b", re.IGNORECASE)
_SYSTEMIC = re.compile(r"\bintravenous\b|\bsystemic\b|\btotal\b|\bplasma\s+clearance\b", re.IGNORECASE)
# the route "IV" as written ("after IV dosing", "i.v."), not a roman numeral ("BCS class IV", "period IV")
_IV = re.compile(r"(?<![Cc]lass )(?<![Pp]eriod )(?<![Pp]hase )\bIV\b|\bi\.v\.")
_UNCHANGED_URINE = re.compile(r"(\d+(?:\.\d+)?)\s*%[^.;\n]*\bunchanged\b[^.;\n]*\burin|"
                              r"\bunchanged\b[^.;\n]*\burin[^.;\n]*?(\d+(?:\.\d+)?)\s*%", re.IGNORECASE)


@dataclass(frozen=True)
class Stated:
    value: float          # ml/min (absolute) for a clearance, a fraction for F and fe
    words: str            # as written, for the decision
    chips: tuple[Chip, ...] = ()


@dataclass
class Derivation:
    rows: list[InputRow] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)      # how each value was derived
    gaps: list[str] = field(default_factory=list)       # what could not be derived, and why
    chips: tuple[Chip, ...] = ()


def _text(f: CheckedFact) -> str:
    return " ".join(x for x in (f.fact.subject, f.fact.value, f.fact.unit, f.fact.quote, f.fact.note) if x)


def _unit(u: str) -> str:
    return re.sub(r"\s+", "", u).lower().replace("hour", "h").replace("hr", "h")


def _clearance(f: CheckedFact, weight_kg: float | None) -> tuple[float | None, str]:
    """(ml/min, why not) for one clearance fact."""
    if f.number is None:
        return None, f"{f.fact.value!r} is not one number"
    unit = _unit(f.fact.unit or "")
    factor = _ML_MIN.get(unit) or _ML_MIN.get(unit.replace("hr", "h"))
    if factor is None:
        return None, f"the unit {f.fact.unit or 'not stated'!r} is not a clearance unit read here"
    to_ml_min, per_kg = factor
    if per_kg and weight_kg is None:
        return None, "a clearance per kg needs the body weight, which the studies do not state"
    return f.number * to_ml_min * (weight_kg if per_kg else 1.0), ""


def _fraction(f: CheckedFact) -> float | None:
    if f.number is None:
        return None
    percent = "%" in (f.fact.unit or "") or "%" in f.fact.value or f.number > 1
    value = f.number / 100 if percent else f.number
    return value if 0 < value <= 1 else None


def _fe(facts: Sequence[CheckedFact]) -> Stated | None:
    """The fraction of the dose excreted unchanged in urine, from an excretion fact's words."""
    for f in facts:
        if f.ok and f.fact.field == "adme.excretion" and (m := _UNCHANGED_URINE.search(_text(f))):
            pct = float(m.group(1) or m.group(2))
            if 0 < pct <= 100:
                return Stated(pct / 100, f"{pct:g} % of the dose unchanged in urine", (f.chip,) if f.chip else ())
    return None


def _own_words(f: CheckedFact) -> str:
    """The words that qualify a clearance fact: its subject and note, and of its quote only the clause holding its value
    ("Total clearance is 500 mL/min, of which renal clearance 400 mL/min": the first clause for 500)."""
    clauses = [c for c in re.split(r"[.;,]\s+|\n", f.fact.quote or "") if f.fact.value and f.fact.value in c]
    quote = clauses[0] if clauses else f.fact.quote
    return " ".join(x for x in (f.fact.subject, f.fact.note, quote) if x)


def _kind(f: CheckedFact) -> str | None:
    text = _own_words(f)
    return "renal" if _RENAL.search(text) else "apparent" if _APPARENT.search(text) else \
        "total" if _SYSTEMIC.search(text) or _IV.search(text) else None


def stated(facts: Sequence[CheckedFact], weight_kg: float | None,
           tolerance_percent: float = 10.0) -> tuple[dict[str, Stated], list[str]]:
    """What the files state: total CL, CL/F, renal CL (each in ml/min), F and fe; and why a clearance fact is not used.
    Two facts of one kind more than `tolerance_percent` apart are a conflict: neither is used, and that is said."""
    out: dict[str, Stated] = {}
    unused: list[str] = []
    seen: dict[str, list[Stated]] = {}
    for f in facts:
        if not f.ok or f.fact.field != "adme.cl":
            continue
        kind = _kind(f)
        written = f"{f.fact.value} {f.fact.unit}".strip()
        if kind is None:
            unused.append(f"clearance {written}: the files do not say whether it is CL (IV) or CL/F")
            continue
        value, why = _clearance(f, weight_kg)
        if value is None:
            unused.append(f"clearance {written}: {why}")
        else:
            seen.setdefault(kind, []).append(Stated(value, written, (f.chip,) if f.chip else ()))
    names = {"renal": "renal clearances", "apparent": "values of CL/F", "total": "total clearances"}
    for kind, values in seen.items():
        low, high = min(v.value for v in values), max(v.value for v in values)
        if high > low * (1 + tolerance_percent / 100):
            unused.append(f"the files state {names[kind]} that disagree ({', '.join(v.words for v in values)}): choose one "
                          "on Inputs")
        else:
            out[kind] = values[0]
    bio = next((f for f in facts if f.ok and f.fact.field == "adme.bioavailability" and _fraction(f) is not None), None)
    if bio is not None:
        out["F"] = Stated(_fraction(bio), f"{bio.fact.value} {bio.fact.unit}".strip(), (bio.chip,) if bio.chip else ())  # type: ignore[arg-type]
    if (fe := _fe(facts)) is not None:
        out["fe"] = fe
    return out, unused


def derive(facts: Sequence[CheckedFact], *, fu: float | None, weight_kg: float | None,
           tolerance_percent: float = 10.0) -> Derivation | None:
    """The pathways the facts support (see the module docstring), and why not where they do not; None when the files
    state no clearance at all."""
    got, unused = stated(facts, weight_kg, tolerance_percent)
    if not any(k in got for k in ("total", "apparent", "renal")) and not unused:
        return None
    d = Derivation(gaps=list(unused))
    cl = got.get("total")
    if cl is None and "apparent" in got and "F" in got:
        a, f = got["apparent"], got["F"]
        cl = Stated(a.value * f.value, f"CL/F {a.words} x F {f.words}", a.chips + f.chips)
        d.steps.append(f"CL = CL/F x F = {a.value:.4g} ml/min x {f.value:g} = {cl.value:.4g} ml/min")
    elif cl is not None:
        d.steps.append(f"CL = {cl.value:.4g} ml/min (stated: {cl.words})")
    elif "apparent" in got:
        d.gaps.append("CL/F is stated but not the bioavailability F, so CL is not known")
    clr = got.get("renal")
    if clr is not None:
        d.steps.append(f"CLr = {clr.value:.4g} ml/min (stated: {clr.words})")
    elif cl is not None and "fe" in got:
        fe = got["fe"]
        clr = Stated(fe.value * cl.value, f"fe {fe.words} x CL", fe.chips + cl.chips)
        d.steps.append(f"CLr = fe x CL = {fe.value:g} x {cl.value:.4g} ml/min = {clr.value:.4g} ml/min")
    else:
        d.gaps.append("the renal clearance is not stated, nor the fraction excreted unchanged in urine with CL")
    if clr is not None:
        if fu is None or fu <= 0:
            d.gaps.append("the kidney's GFR fraction needs the fraction unbound, which is not in the room")
        else:
            gfr = clr.value / (fu * GFR_ML_MIN)
            d.steps.append(f"GFR fraction = CLr / (fu x GFR) = {clr.value:.4g} / ({fu:g} x {GFR_ML_MIN:g} ml/min, GFR "
                           f"assumed) = {gfr:.4g}" + (" (above 1: filtration plus tubular secretion)" if gfr > 1 else ""))
            d.rows.append(InputRow(block="compound", name="elim.renal.gfr_fraction", label="GFR fraction (Glomerular Filtration)",
                                   value=round(gfr, 4), unit="", status="calculated", sources=clr.chips, decision=DECISION,
                                   note=d.steps[-1]))
    if cl is not None and clr is not None:
        hepatic = cl.value - clr.value
        if hepatic <= 0:
            d.gaps.append(f"CL - CLr = {hepatic:.4g} ml/min: no hepatic pathway (the drug is cleared by the kidney)")
        elif weight_kg is None:
            d.gaps.append("the hepatic plasma clearance (ml/min/kg) needs the body weight, which the studies do not state")
        else:
            per_kg = hepatic / weight_kg
            d.steps.append(f"hepatic plasma clearance = (CL - CLr) / body weight = {hepatic:.4g} ml/min / {weight_kg:g} kg "
                           f"= {per_kg:.4g} ml/min/kg")
            d.rows.append(InputRow(block="compound", name="elim.hepatic.total.plasma_clearance",
                                   label="Plasma clearance (Total Hepatic Clearance)", value=round(per_kg, 4), unit="ml/min/kg",
                                   status="calculated", sources=cl.chips + clr.chips, decision=DECISION, note=d.steps[-1]))
    elif cl is None:
        d.gaps.append("the total clearance CL is not known, so the liver's share is not")
    d.chips = tuple(dict.fromkeys(c for r in d.rows for c in r.sources))
    return d


def decision(d: Derivation) -> RoomDecision:
    """The room's decision on a derivation: send the derived pathways, or enter elimination on Inputs instead."""
    derived = "; ".join(f"{r.name} = {r.value:g} {r.unit}".rstrip() for r in d.rows) or "nothing"
    return RoomDecision(
        id=DECISION, title="Elimination pathways",
        question="Send the elimination pathways derived from the files' clearances, or enter them on Inputs?",
        options=(Option(id="derive", label=f"Send the derived pathways: {derived}", detail="; ".join(d.steps)),
                 Option(id="inputs", label="Enter the elimination on Inputs instead",
                        detail="nothing is sent for elimination; Inputs asks for a pathway")),
        suggested="derive" if d.rows else "inputs",
        why="; ".join(d.steps + [f"not derived: {g}" for g in d.gaps] + ["rules UNVERIFIED until the SME signs them"]),
        evidence=d.chips[:3])
