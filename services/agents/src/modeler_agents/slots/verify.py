"""The verifier (T15; plan 2026-12-05 slot-first Data room, decisions 4 and 5): a second, public source and a magnitude
check for each Compound and ADME candidate, before a person sees it.

A literature permeability was once read 10^8 off and nothing caught it. Here, per candidate with a value:
- both values (the candidate's and each public source's) are converted by code to the slot's storage unit
  (`pbpk_domain.parameter_units`, MS-01 §2.2) and checked against the registry's physical bounds
  (`parameters.physical_range`: outside is flagged, never refused; the same test as `modeler_project.evidence`, with
  the GFR fraction's computed ceiling 1 / (FF × fu) as its upper bound where the plan has one, T44);
- the candidate is compared with each public value by the slot's own check (`pbpk_domain.slots` catalog: relative
  |a−b|/b with b the public value, absolute, fold max/min, or exact) and tolerance. The tolerances are the catalog's,
  science content (UNVERIFIED, owner approval); nothing here sets one.

The outcome per candidate:
- ``matched``: at least one public value, and every comparable one within the tolerance (a slot of several values, the
  pKa family, matches when one public value is within it: the others are the compound's other pKas);
- ``differs``: a public value outside it; the candidate's value and source and every public value and its source are
  kept side by side, for a person to choose (decision 3);
- ``not_found``: no public source gave a value (or the lookup failed: its reason is kept);
- ``not_checked``: nothing to verify (no value, a word value, a check of kind none, a product-specific slot where the
  client wins, or a unit code cannot convert: the reason says which).

- ``unavailable``: the lookup could not run (`LookupUnavailable`: the model is down or none is configured); no public
  value is given in its place, and the reason starts "lookup unavailable".

The lookup is injected (`Lookup`: slot, compound name → public values) and must be given the free base's name. The
tests script it. `pubchem_lookup` reads the molecular weight from PubChem (`structured_sources.PubChem`, which takes a
`public_cache` transport); `slots.public_lookup` (T38) has a model read the web search and Europe PMC for the other
Compound/ADME slots and returns the same `PublicValue`s, each with its URL or DOI and the quote it read. `combined`
asks several lookups. Nothing here writes the CPF or the room; the verdicts are for the room's review (T17).
"""

from __future__ import annotations

import math
import re
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_agents.compound_sources import _MW
from modeler_agents.slots.compound import SlotCandidate
from modeler_project.dataroom.dosecard import SALT_WORDS
from pbpk_domain import parameters
from pbpk_domain import slots as slot_catalog
from pbpk_domain.parameter_units import ConversionError, to_storage_unit
from pbpk_domain.slots import Slot

# the blocks whose values are the compound's own, so a public source can confirm them; product-specific blocks
# (formulation, administration, ...) are the client's (decision 5: client wins)
BLOCKS = ("compound", "adme")
Outcome = Literal["matched", "differs", "not_found", "not_checked", "unavailable", "pending"]
# the time the public checks have (T59): one lookup, and all of a room's lookups together; a check not finished in time is
# "pending", named, never dropped and never verified (`timed`)
LOOKUP_LIMIT_S = 180
CHECK_LIMIT_S = 900
_EPS = 1e-12
# a number as a document writes it: thousands grouped by commas allowed ("1,250.5"); a decimal comma ("0,85") is not read
_NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?(?:[eE][+-]?\d+)?|[+-]?\.\d+(?:[eE][+-]?\d+)?")


class LookupFailed(RuntimeError):
    """A lookup could not answer (a source unreachable or its answer unreadable)."""


class LookupPending(LookupFailed):
    """The lookup did not finish in its time (or the checks' total time was used up before it started): the slot's
    public check is "pending", named, not "not found" and never verified (T59)."""


class LookupUnavailable(LookupFailed):
    """The lookup could not run at all (its model down or not configured): the slot is "lookup unavailable", never a
    value."""


class PublicValue(BaseModel):
    """A value a public source states for the slot: as the source writes it, with where it is written."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float = Field(allow_inf_nan=False)
    unit: str = ""
    source: str                     # the source as a person cites it (e.g. "PubChem CID 4091", a paper's reference)
    url: str = ""
    quote: str = ""
    doi: str = ""
    # what qualifies the value, as the source states it: ph, form (salt or base), species, pka_type (acid or base)
    conditions: dict[str, str] = Field(default_factory=dict)


class Comparison(PublicValue):
    """A public value checked: in the slot's storage unit, within the slot's tolerance or not, and its own flags."""

    stored: float | None = None
    within: bool | None = None      # None: not compared (a unit code cannot convert)
    flags: tuple[str, ...] = ()


class Verdict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slot_id: str
    outcome: Outcome
    candidate_value: float | str | None = None
    candidate_unit: str = ""
    candidate_source: str = ""      # the file and page the candidate is quoted from
    candidate_stored: float | None = None
    storage_unit: str = ""
    check: str = ""                 # the slot's check in words, e.g. "relative, within 1%"
    public: tuple[Comparison, ...] = ()
    flags: tuple[str, ...] = ()     # the candidate's: outside the physical bounds, a unit code cannot convert, 10^n apart
    reason: str


Lookup = Callable[[Slot, str], Sequence[PublicValue]]


HUMAN = ("human", "humans", "man", "healthy volunteers", "homo sapiens")


def _conditions(conditions: dict[str, str]) -> str:
    words = {"ph": "pH {}", "form": "form {}", "species": "species {}", "pka_type": "pKa type {}", "share": "{} share"}
    return ", ".join(words.get(k, k + " {}").format(v) for k, v in conditions.items())


def _shown(value: float | str | None) -> str:
    return f"{value:g}" if isinstance(value, float | int) else str(value)


def _number(value: Any) -> float | None:
    """A finite number, or None (a word, NaN, infinity, or a decimal comma code will not guess at)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, float | int):
        number = float(value)
    elif _NUMBER.fullmatch(text := str(value).strip()):
        number = float(text.replace(",", ""))
    else:
        return None
    return number if math.isfinite(number) else None


def _floats(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def _key(slot: Slot) -> str:
    return slot.cpf_keys[0] if slot.cpf_keys else ""


def _several(slot: Slot) -> bool:
    """The slot holds several values of one kind (a key family such as the pKas)."""
    return any(k.endswith((".", "[")) for k in slot.cpf_keys)


def _stored(slot: Slot, value: float, unit: str) -> tuple[float, str]:
    """The value in the slot's storage unit (code's conversion), and that unit's name; ConversionError when code cannot."""
    got = to_storage_unit(_key(slot), value, unit or None)
    return got.value, got.unit or slot.unit or ""


_OUTSIDE = "is outside the physical bounds"


def _bounds_flag(slot: Slot, stored: float, unit: str, whose: str, gfr_ceiling: float | None = None) -> str | None:
    key = _key(slot)
    bounds = parameters.physical_range(key, gfr_ceiling)
    if bounds is None or bounds[0] < stored <= bounds[1]:
        return None
    ceiling = parameters.canonical(key) == parameters.CEILING_KEY and gfr_ceiling is not None
    return (f"{whose} {stored:g} {unit} {_OUTSIDE} ({parameters.range_words(bounds)} {unit}) of "
            f"{key}{' (the ceiling 1 / (FF × fu) computed for the plan)' if ceiling else ''}: check the unit and the "
            "exponent").replace("  ", " ").replace(" )", ")")


def check_words(slot: Slot) -> str:
    c = slot.check
    if c.kind == "relative":
        return f"relative, within {c.tolerance * 100:g}%"  # type: ignore[operator]
    if c.kind == "absolute":
        return f"absolute, within ±{c.tolerance:g}" + (f" {slot.unit}" if slot.unit and slot.unit != "dimensionless" else "")
    if c.kind == "fold":
        return f"fold, within {c.tolerance:g}-fold"
    return c.kind


def within(slot: Slot, candidate: float, public: float) -> bool:
    """The slot's check of the candidate against a public value (the catalog's kind and tolerance)."""
    c = slot.check
    if c.kind == "relative":
        if abs(public) < _EPS:
            return abs(candidate) < _EPS
        return abs(candidate - public) / abs(public) <= c.tolerance + _EPS  # type: ignore[operator]
    if c.kind == "absolute":
        return abs(candidate - public) <= c.tolerance + _EPS  # type: ignore[operator]
    if c.kind == "fold":
        if candidate <= 0 or public <= 0:
            return abs(candidate - public) < _EPS
        return max(candidate, public) / min(candidate, public) <= c.tolerance + _EPS  # type: ignore[operator]
    if c.kind == "exact":
        return abs(candidate - public) <= _EPS * max(1.0, abs(public))
    raise ValueError(f"{slot.id}: a check of kind {c.kind} compares nothing")


def _decades(slot: Slot, a: float, b: float) -> str | None:
    """Two positive values a whole power of ten (≥ 10^2) apart: a mistaken unit or exponent, said so. Not for a value
    stored without a unit (logP, pKa: already logarithms, or counts)."""
    if a <= 0 or b <= 0 or parameters.storage_family(_key(slot)) in (None, False):
        return None
    apart = abs(math.log10(a / b))
    n = round(apart)
    if n >= 2 and abs(apart - n) < 0.05:
        return f"the candidate and a public value are 10^{n} apart: a unit or exponent read wrong in one of them"
    return None


def verifiable(slot: Slot) -> str | None:
    """Why the slot is not verified against a public source, or None when it is."""
    if slot.building_block not in BLOCKS:
        return f"a {slot.building_block} slot is product-specific: the client's value stands (decision 5)"
    if slot.check.kind == "none":
        return "the slot's check is 'none': not compared"
    return None


def verify_one(candidate: SlotCandidate, slot: Slot, compound: str, lookup: Lookup, *,
               gfr_ceiling: float | None = None) -> Verdict:
    """One candidate's verdict. `gfr_ceiling`: the GFR fraction's ceiling 1 / (FF × fu) the plan computes, its upper
    physical bound in place of the registry's 10 (T44; `parameters.physical_range`)."""
    base: dict[str, Any] = {"slot_id": slot.id, "candidate_value": candidate.value, "candidate_unit": candidate.unit,
                            "candidate_source": " ".join(p for p in (candidate.file, candidate.page) if p),
                            "storage_unit": slot.unit or "", "check": check_words(slot)}
    if why := verifiable(slot):
        return Verdict(**base, outcome="not_checked", reason=why)
    value = _number(candidate.value)
    if value is None:
        if candidate.value is None:
            why = "no value to verify"
        elif isinstance(candidate.value, str) and not _floats(candidate.value.replace(",", ".")):
            why = (f"'{candidate.value}' is a word value (a method, a partner or a type): a modelling choice or the "
                   "client's statement, not compared with a public number")
        else:
            why = f"the value {candidate.value!r} is not a number code reads (no NaN, infinity or decimal comma)"
        return Verdict(**base, outcome="not_checked", reason=why)

    try:
        stored, unit = _stored(slot, value, candidate.unit)
    except ConversionError as exc:
        flag = f"the candidate's unit: {exc}"
        return Verdict(**base, flags=(flag,), outcome="not_checked",
                       reason=f"the candidate's unit cannot be converted by code, so it is not compared; {flag}")
    base["storage_unit"] = unit
    flags = [f] if (f := _bounds_flag(slot, stored, unit, "the candidate", gfr_ceiling)) else []

    try:
        found = list(lookup(slot, compound))
    except LookupPending as exc:
        return Verdict(**base, candidate_stored=stored, flags=tuple(flags), outcome="pending", reason=str(exc)[:500])
    except LookupUnavailable as exc:
        why = str(exc) if str(exc).startswith("lookup unavailable") else f"lookup unavailable: {exc}"
        return Verdict(**base, candidate_stored=stored, flags=tuple(flags), outcome="unavailable", reason=why[:500])
    except Exception as exc:  # noqa: BLE001 - a lookup's failure is this candidate's "not found", never the batch's stop
        return Verdict(**base, candidate_stored=stored, flags=tuple(flags), outcome="not_found",
                       reason=f"no public value: the lookup failed ({type(exc).__name__}: {exc})"[:500])

    compared: list[Comparison] = []
    for p in found:
        own: list[str] = []
        p_stored: float | None = None
        ok: bool | None = None
        try:
            p_stored, p_unit = _stored(slot, p.value, p.unit)
            if f := _bounds_flag(slot, p_stored, p_unit, f"{p.source}'s value", gfr_ceiling):
                own.append(f)
            if (species := p.conditions.get("species", "")) and species.strip().lower() not in HUMAN:
                own.append(f"measured in {species}, not in humans: not compared with the candidate")
            else:
                ok = within(slot, stored, p_stored)
        except ConversionError as exc:
            own.append(f"its unit: {exc}")
        compared.append(Comparison(**p.model_dump(), stored=p_stored, within=ok, flags=tuple(own)))

    checked = [c for c in compared if c.within is not None]
    differing = [c for c in checked if not c.within]
    if _several(slot) and any(c.within for c in checked):
        differing = []                       # the other public values are the compound's other values of the family
    for c in differing:
        if (f := _decades(slot, stored, c.stored)) and f not in flags:  # type: ignore[arg-type]
            flags.append(f)
        if c.conditions and (f := f"{c.source}'s value is stated with {_conditions(c.conditions)}: check that the "
                                  "candidate's are the same") not in flags:
            flags.append(f)
    if differing and slot.salt_sensitive:
        flags.append("the slot is the free base's: check whether a public value is a salt's")

    done = {"candidate_stored": stored, "public": tuple(compared), "flags": tuple(flags)}
    if not found:
        return Verdict(**base, **done, outcome="not_found", reason="no public source gave a value for this slot")
    if not checked:
        return Verdict(**base, **done, outcome="not_found",
                       reason="the public values' units cannot be converted by code, so none is compared")
    mine = f"{_shown(candidate.value)} {candidate.unit} ({base['candidate_source'] or 'the candidate'})"
    if differing:
        theirs = "; ".join(f"{_shown(c.value)} {c.unit} ({c.source})" for c in differing)
        return Verdict(**base, **done, outcome="differs",
                       reason=f"{mine} differs from {theirs}: outside the slot's check ({check_words(slot)})")
    theirs = "; ".join(f"{_shown(c.value)} {c.unit} ({c.source})" for c in checked if c.within)
    return Verdict(**base, **done, outcome="matched", reason=f"{mine} agrees with {theirs} ({check_words(slot)})")


def verify(candidates: Sequence[SlotCandidate], compound: str, lookup: Lookup, *,
           gfr_ceiling: float | None = None) -> tuple[Verdict, ...]:
    """One verdict per candidate, in order (a candidate of a slot the catalog does not know is not checked)."""
    out = []
    for c in candidates:
        try:
            slot = slot_catalog.get(c.slot_id)
        except KeyError:
            out.append(Verdict(slot_id=c.slot_id, outcome="not_checked", candidate_value=c.value,
                               candidate_unit=c.unit, reason="no such slot in the catalog"))
            continue
        out.append(verify_one(c, slot, compound, lookup, gfr_ceiling=gfr_ceiling))
    return tuple(out)


def pubchem_lookup(pubchem: Any) -> Lookup:
    """The molecular weight from PubChem's property table, for the free base's name (a salt's name would give the salt's
    record, so it is refused). Other slots: none."""
    def lookup(slot: Slot, compound: str) -> list[PublicValue]:
        if slot.id != "compound.molecular_weight":
            return []
        if SALT_WORDS.search(compound):
            raise LookupFailed(f"'{compound}' names a salt: PubChem would give the salt's molecular weight; look up the "
                               "free base")
        record = pubchem.properties(compound)
        m = _MW.search(record.text)
        if m is None:
            return []
        return [PublicValue(value=float(m.group(1)), unit="g/mol", source=f"PubChem CID {record.cid}",
                            url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{record.cid}", quote=m.group(0))]

    return lookup


def combined(*lookups: Lookup) -> Lookup:
    """Every lookup's values for the slot, in order. A lookup that fails is passed over while another gives values;
    when none gives any, the first failure stands (an unavailable model stays "lookup unavailable", not "not found")."""
    def lookup(slot: Slot, compound: str) -> list[PublicValue]:
        found: list[PublicValue] = []
        failed: list[Exception] = []
        for one in lookups:
            try:
                found += list(one(slot, compound))
            except Exception as exc:  # noqa: BLE001 - kept, raised below when nothing else answered
                failed.append(exc)
        if not found and failed:
            raise next((e for e in failed if isinstance(e, LookupUnavailable)), failed[0])
        return found

    return lookup


def timed(lookup: Lookup, *, each_s: float = LOOKUP_LIMIT_S, total_s: float = CHECK_LIMIT_S,
          clock: Callable[[], float] = time.monotonic) -> Lookup:
    """`lookup` with a time limit (T59): a call that does not answer in `each_s` seconds raises `LookupPending` naming
    its slot (the call is left to finish on its own thread; its answer is dropped), and once `total_s` seconds have gone
    since the first call, later calls are pending without being started. Other slots go on: one slow check never blocks
    the rest."""
    started: list[float] = []

    def limited(slot: Slot, compound: str) -> list[PublicValue]:
        now = clock()
        if not started:
            started.append(now)
        left = total_s - (now - started[0])
        if left <= 0:
            raise LookupPending(f"pending: the public check for {slot.id} was not started, the {total_s:g} s the public "
                                "checks have were used up")
        box: dict[str, Any] = {}

        def run() -> None:
            try:
                box["found"] = list(lookup(slot, compound))
            except BaseException as exc:  # noqa: BLE001 - handed to the caller's thread
                box["error"] = exc

        worker = threading.Thread(target=run, daemon=True, name=f"public-check-{slot.id}")
        worker.start()
        worker.join(min(each_s, left))
        if worker.is_alive():
            raise LookupPending(f"pending: the public check for {slot.id} did not finish in {min(each_s, left):g} s")
        if "error" in box:
            raise box["error"]
        return box["found"]

    return limited


def pending_slots(verdicts: dict[str, Sequence[Verdict]]) -> list[str]:
    """The slots whose public check is pending, by id, in the order they were checked."""
    return [v.slot_id for block in verdicts.values() for v in block if v.outcome == "pending"]


def _rechecked(row: dict[str, Any], gfr_ceiling: float | None) -> dict[str, Any]:
    """A stored verdict with its physical-bounds flags redone (the GFR fraction's only; any other verdict as it was)."""
    try:
        slot = slot_catalog.get(str(row.get("slot_id", "")))
    except KeyError:
        return row
    if parameters.canonical(_key(slot)) != parameters.CEILING_KEY:
        return row
    unit = row.get("storage_unit") or slot.unit or ""

    def redo(flags: Sequence[str], value: Any, whose: str) -> list[str]:
        kept = [f for f in flags if _OUTSIDE not in f]
        new = _bounds_flag(slot, float(value), unit, whose, gfr_ceiling) if isinstance(value, int | float) else None
        return ([new] if new else []) + kept

    public = [{**p, "flags": redo(p.get("flags", ()), p.get("stored"), f"{p.get('source', '')}'s value")}
              for p in row.get("public", ())]
    return {**row, "flags": redo(row.get("flags", ()), row.get("candidate_stored"), "the candidate"), "public": public}


def _bounds_named(row: dict[str, Any]) -> list[list[tuple[float, ...]]]:
    """The numbers each physical-bounds flag of a verdict names (the value and its bounds), whatever its wording."""
    def numbers(flags: Sequence[str]) -> list[tuple[float, ...]]:
        return [tuple(float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?", f)) for f in flags if _OUTSIDE in f]

    return [numbers(row.get("flags", ())), *(numbers(p.get("flags", ())) for p in row.get("public", ()))]


def recheck_bounds(store: Any, *, gfr_ceiling: float | None) -> list[str]:
    """Redo the physical-bounds flags of the stored GFR-fraction verdicts against `gfr_ceiling` (PK-Sim's kidney reading
    came after they were made, T45): the candidate's and each public value's, from the values in the storage unit the
    verdict kept. Nothing else changes, and the verdicts still name the candidates they checked. Returns the slot ids
    whose flags changed."""
    changed: list[str] = []
    for block in BLOCKS:
        got = store.slot_verdicts(block)
        if not got:
            continue
        verdicts, touched = [], []
        for row in got.get("verdicts", ()):
            redone = _rechecked(row, gfr_ceiling)
            if _bounds_named(redone) != _bounds_named(row):      # a flag reworded alone (before T45: "0–10") is kept
                touched.append(row["slot_id"])
                verdicts.append(redone)
            else:
                verdicts.append(row)
        if touched and store.slot_verdicts(block) == got:      # a verify run since wrote newer verdicts: they stand
            changed.extend(touched)
            store.put_slot_verdicts(block, verdicts, compound=got.get("compound", ""),
                                    candidates_at=str(got.get("candidates_at", "")))
    return changed


def free_base_name(name: str) -> str:
    """The drug's name without its salt words ("metformin hydrochloride" -> "metformin"): the name a lookup takes."""
    return re.sub(r"\s+", " ", SALT_WORDS.sub(" ", name)).strip() or name.strip()


def verify_room(store: Any, lookup: Lookup, *, compound: str, gfr_ceiling: float | None = None) -> dict[str, tuple[Verdict, ...]]:
    """Verify the room's stored Compound and ADME candidates (T17) and store the verdicts beside them, each block's
    naming the candidates it checked. An elimination scenario is not a value: it is left to Inputs, not verified."""
    base = free_base_name(compound)
    out: dict[str, tuple[Verdict, ...]] = {}
    for block in BLOCKS:
        stored = store.slot_candidates(block)
        if not stored:
            continue
        candidates = [SlotCandidate.model_validate({k: v for k, v in c.items() if k in SlotCandidate.model_fields})
                      for c in stored.get("candidates", ()) if "pathways" not in c]
        out[block] = verify(candidates, base, lookup, gfr_ceiling=gfr_ceiling)
        store.put_slot_verdicts(block, [v.model_dump(mode="json") for v in out[block]], compound=base,
                                candidates_at=str(stored.get("at", "")))
    return out


__all__ = ["BLOCKS", "Comparison", "Lookup", "LookupFailed", "LookupPending", "LookupUnavailable", "PublicValue", "Verdict",
           "check_words", "combined", "free_base_name", "pending_slots", "pubchem_lookup", "timed", "verifiable", "verify", "verify_one", "verify_room",
           "within"]
