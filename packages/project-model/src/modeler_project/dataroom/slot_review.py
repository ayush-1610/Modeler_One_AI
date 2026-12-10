"""The room as the review queue (T17; plan 2026-12-05 slot-first Data room, decisions 3, 5 and 7; P6's decision path).

Per slot the slot agents filled (`DataRoomStore.put_slot_candidates`, T14/T16), the person sees the candidate from the
client's files and, beside it, what the verifier (T15, with T38's public lookups) found: ``matched`` (one value),
``differs`` (both values, both sources), ``not_found``, ``not_checked``, ``unavailable`` or ``pending`` (the lookup did not finish in time). The person only confirms:
[Accept] takes the suggested value, or they pick one of the two shown side by side. Each choice is a room decision
(`slot:<slot id>`, audited as the person's) and goes to the CPF as theirs: an evidence item the person proposes and
accepts, with the chosen value's own source (the client's file and page, or the public source's URL or DOI), the other
standing values of that CPF id rejected as not chosen, then the inputs assembled again in the person's name. The
agents' candidates are inputs, never written to the CPF directly: nothing here runs without a person's click.

The owner's rules (2026-12-08, from T3-S10):
- the suggestion is the client's value. A product-specific slot (a block the verifier does not check against public
  sources: formulation, administration, ...) takes the client's value; a public value that differs is shown beside it,
  never offered in its place. A compound or ADME slot offers the differing public value as the second of two;
- a value of another product (a combination product's label: "sitagliptin and metformin") is shown, never offered;
- a salt-sensitive value is the free base's; what the file states (the salt's, with its counterion) is shown with it.

Only a slot filled by one CPF id is settled here; a family (the pKas, the elimination pathways) is settled on Inputs,
as before (said on the row).

Every block (T43): the Administration, Events and Individual slots (T39–T41) have no CPF id (the CPF holds compound
parameters; the route, regimen, meals and individual are the study record's, per arm). Their choice is the person's
room decision `slot:<id>` with the value chosen (the owner, 2026-12-09: no CPF change). The study record the send would
write is read beside it: an arm whose record holds another value shows both, and the send is blocked until the person
settles it (`study_differences`): they keep the study record's value here (`STUDY`), or change the study. Writing the
study record from the review is a follow-up. The families stay on Inputs.

The dose (T69): the slot agents' free-base dose is read against each arm's record before anyone accepts it (T66: they
had 389.9288 mg of metformin, the record 500 mg of its hydrochloride, and nothing compared the two). A record that holds
another dose blocks the send until the person keeps the record's dose here (saying why) or changes the study (the dose
basis, the molecular weights); accepting the agents' dose is their room decision, as for every study slot.

A combination product is caught by its brand name too (T43): a brand the room's own files declare as the compound with
another ingredient ("ZITUVIMET (sitagliptin and metformin HCl)") marks its label file and every text naming it as
another product's (`combination_brands`); no list of brands is typed. A literature value of a product-specific CPF id is
refused at write time (`evidence_register.propose`) and shown here beside the client's value, never offered.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict

from modeler_project.artifacts import ArtifactKind
from modeler_project.dataroom.publish import literature_files_of
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.evidence import EvidenceItem, EvidenceState, Extraction, SourceRef, SourceType
from pbpk_domain import parameters
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

if TYPE_CHECKING:
    from modeler_project.blinded_sources import BlindedSources
    from modeler_project.dataroom.withheld import RoomWithheld

BLOCKS = ("compound", "adme", "administration", "events", "individual")   # the blocks slot agents fill (T14, T16, T39–T41)
STUDY_BLOCKS = ("administration", "events", "individual")                   # their values are the study record's, per arm
VERIFIED = ("compound", "adme")            # the blocks the verifier checks against public sources (T15 `BLOCKS`)
PREFIX = "slot:"                           # a slot choice's room decision id
EVIDENCE_PREFIX = "ev-sr"                  # the evidence ids a slot choice gives (never "ev-dr": a send does not supersede it)
FILE = "file"                              # the option of the candidate from the client's files
STUDY = "study"                            # a study slot's choice: keep the study record's value (T43)
DOSE = "administration.dose"               # compared with the records before anyone accepts it (T69)
Outcome = Literal["matched", "differs", "not_found", "not_checked", "unavailable", "pending", ""]
_STOP = {"the", "of", "and", "or", "with", "for", "base", "free", "salt", "form", "as", "in", "a", "an", "to", "mg", "tablet",
         "tablets", "oral", "solution", "hydrochloride", "hcl", "sodium", "potassium"}


class ReviewError(ValueError):
    """A choice the review cannot take (no such option, one not offered, a family slot)."""


class SlotOption(BaseModel):
    """One value a person can take for the slot, with where it is written."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str                                # "file" or "public-<n>"
    value: float | str
    unit: str = ""
    kind: Literal["client", "literature", "public"]   # a refused literature write (T43) is "literature", never offered
    source: str                            # as a person cites it: the file and page, or the public source
    url: str = ""
    doi: str = ""
    quote: str = ""
    within: bool | None = None             # a public value: within the slot's check of the candidate (None: not compared)
    offered: bool = True
    why_not: str = ""                      # when not offered: why (product-specific, another product's, agrees)
    note: str = ""                         # what qualifies the value (the salt stated, the conditions)


class StudyValue(BaseModel):
    """What an arm's study record (as the send would write it) holds for a study slot, beside the person's choice."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    arm: str                               # the record's study id ("<study>-<treatment>")
    value: str                             # as shown ("none" when the arm has none)
    differs: bool                          # from the value the person accepted


class SlotReview(BaseModel):
    """A slot's review row: the verifier's outcome, the options, the suggestion and the person's choice."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    slot_id: str
    outcome: Outcome = ""
    reason: str = ""
    check: str = ""
    flags: tuple[str, ...] = ()
    options: tuple[SlotOption, ...] = ()
    suggested: str | None = None
    settle_here: bool = True
    settle_note: str = ""
    chosen: str | None = None
    chosen_by: str = ""
    chosen_at: str = ""
    chosen_reason: str = ""
    lands: Literal["cpf", "decision", ""] = ""      # where a choice goes: the CPF, or the room decision only (T43)
    study: tuple[StudyValue, ...] = ()               # the study records beside an accepted study slot's value (T43)
    study_differs: bool = False                      # an arm's record holds another value: the send waits (T43)


def _shown(value: Any) -> str:
    return f"{value:g}" if isinstance(value, float) else str(value)


# WHO INN stems that end a drug's name: a word joined to the compound by "and" counts as a second active ingredient only
# with one of them ("sitagliptin and metformin"; not "metformin and renal secretion"). "/" and "+" join two products' names
_INN_STEMS = ("gliptin", "formin", "gliflozin", "glitazone", "vir", "statin", "pril", "sartan", "olol", "azole", "tinib",
              "cillin", "mycin", "oxacin", "cycline", "dipine", "parin", "setron", "tidine", "triptan", "afil", "lukast",
              "azepam", "caine", "dronate", "semide", "thiazide", "zosin", "terol", "sone", "olone", "profen", "coxib",
              "peridone", "oxetine", "triptyline", "mab", "glinide", "glutide", "zolamide", "dazole", "conazole", "pine")


def other_product(text: str, compound: str) -> str | None:
    """The other active ingredient a text pairs the compound with ("sitagliptin and metformin", "sitagliptin/
    metformin HCl", "metformin + sitagliptin"): a combination product's value. None when it names no other. Reads the
    words only (a URL's path is not read): a brand name alone is not caught."""
    name = compound.strip().split()[0].lower() if compound.strip() else ""
    if not name or not text:
        return None
    low = text.lower()
    salt = r"(?:\s+(?:hydrochloride|hcl|sodium|potassium|phosphate|sulfate|maleate|mesylate))?"
    joined = r"\s*(/|\+|\band\b)\s*"
    for pattern, word_at, join_at in ((rf"\b([a-z][a-z-]{{3,}}){salt}{joined}{re.escape(name)}\b", 1, 2),
                                      (rf"\b{re.escape(name)}{salt}{joined}([a-z][a-z-]{{3,}})\b", 2, 1)):
        for m in re.finditer(pattern, low):
            word, join = m.group(word_at), m.group(join_at)
            if word == name or word in _STOP:
                continue
            if join != "and" or word.endswith(_INN_STEMS):
                return word
    return None


# a brand as a label declares it: a capitalised name (or one marked ® / ™) followed by its ingredients in brackets,
# "ZITUVIMET (sitagliptin and metformin HCl) tablets"
_BRAND = re.compile(r"\b([A-Z][A-Z0-9-]{3,}|[A-Z][A-Za-z0-9-]{3,}\s*[®™])\s*\(([^()]{3,160})\)")
_HEAD_LINES = 40                          # a file declares its own product in its first lines (a label's title)
# capitalised words a document uses as headings before a bracket, never a brand
_NOT_BRANDS = {"STUDY", "TABLE", "FIGURE", "REPORT", "PART", "SECTION", "COHORT", "PERIOD", "TREATMENT", "PRODUCT", "PRODUCTS",
               "TABLET", "TABLETS", "CAPSULE", "CAPSULES", "DOSE", "DOSES", "DOSING", "ARM", "ARMS", "GROUP", "PHASE", "APPENDIX",
               "LABEL", "DRUG", "DRUGS", "COMBINATION", "INDICATIONS", "USAGE", "CLINICAL", "PHARMACOLOGY", "DESCRIPTION",
               "HIGHLIGHTS", "WARNINGS", "PRECAUTIONS", "INTERACTIONS", "TRIAL", "PROTOCOL", "SYNOPSIS", "SUMMARY", "TITLE",
               "ANNEX", "LISTING", "REFERENCE", "TEST", "COADMINISTRATION", "CO-ADMINISTRATION", "THERAPY", "REGIMEN"}


def combination_brands(texts: Iterable[str], compound: str) -> dict[str, str]:
    """The brands the texts declare as a combination of the compound with another active ingredient, upper-cased, with
    that ingredient ({"ZITUVIMET": "metformin"}). Read from the files' own words, never a typed list of brands."""
    name = compound.strip().split()[0].lower() if compound.strip() else ""
    out: dict[str, str] = {}
    for text in texts:
        for m in _BRAND.finditer(text):
            brand = m.group(1).rstrip("®™ ").upper()
            if brand in _NOT_BRANDS or len(m.group(2).split()) > 8:     # a heading, or a sentence in brackets
                continue
            other = other_product(m.group(2), compound)
            if other and brand.lower() != name:
                out.setdefault(brand, other)
    return out


def _brand_in(text: str, brands: dict[str, str]) -> tuple[str, str] | None:
    for brand, other in brands.items():
        if re.search(rf"(?i)\b{re.escape(brand)}\b", text):
            return brand, other
    return None


def _room_products(store: DataRoomStore, compound: str) -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    """(the combination brands the room's files declare, the files that are a combination product's: by path and name,
    the brand and its other ingredient). A file is one when its name or its first lines name such a brand."""
    from modeler_intake.room import document_text

    if not compound.strip():
        return {}, {}
    every = store.files()
    by_path = {f.path: f for f in every}
    heads: dict[str, list[str]] = {}
    texts: list[str] = []
    for f in every:
        # a duplicate is read as its original (its own document is not kept)
        original = by_path.get(f.duplicate_of or "", f) if f.duplicate_of else f
        doc = store.doc(original.sha256)
        if doc is None:
            heads[f.path] = [f.name]
            continue
        lines = [line for _, part in document_text(doc) for line in part]
        heads[f.path] = [f.name, original.name, *lines[:_HEAD_LINES]]
        if not f.duplicate_of:
            texts.append("\n".join(lines))
    brands = combination_brands(texts, compound)
    files: dict[str, tuple[str, str]] = {}
    names = [f.name for f in every]
    for f in every:
        got = _brand_in("\n".join(heads.get(f.path, [f.name])), brands) if brands else None
        if got:
            files[f.path] = got
            if names.count(f.name) == 1:          # a candidate may cite the bare name: only where it is one file's
                files[f.name] = got
    return brands, files


def _another(text: str, compound: str, brands: dict[str, str]) -> str:
    """Why a text is another product's ("" when it is not): it pairs the compound with another ingredient, or names a
    combination brand."""
    first = compound.split()[0] if compound.strip() else "the compound"
    if other := other_product(text, compound):
        return f"another product's value (it is stated for {first} with {other})"
    if got := _brand_in(text, brands):
        return f"another product's value ({got[0]} is {first} with {got[1]})"
    return ""


def _verifier_checks(slot: Slot) -> bool:
    return slot.building_block in VERIFIED and slot.check.kind != "none"


def _cpf_id(slot: Slot) -> str | None:
    """The one CPF id the slot fills, or None for a family or a slot of several ids."""
    keys = [k for k in slot.cpf_keys if not k.endswith((".", "["))]
    return keys[0] if len(slot.cpf_keys) == 1 and keys else None


def _file_source(candidate: dict[str, Any]) -> str:
    return ", ".join(p for p in (str(candidate.get("file") or ""), str(candidate.get("page") or "")) if p)


def _salt_note(candidate: dict[str, Any]) -> str:
    if candidate.get("stated_form") != "salt" or candidate.get("stated_value") in (None, ""):
        return ""
    stated = f"{_shown(candidate['stated_value'])} {candidate.get('stated_unit') or ''}".strip()
    salt = candidate.get("salt") or "the salt"
    factor = f", factor {candidate['factor']:.4g}" if isinstance(candidate.get("factor"), int | float) else ""
    return f"the file states {stated} for the {salt} salt; the free base's value is used{factor}"


def _options(slot: Slot, candidate: dict[str, Any], verdict: dict[str, Any] | None, compound: str,
             literature: set[str], brands: dict[str, str] | None = None,
             combination_files: dict[str, tuple[str, str]] | None = None) -> tuple[list[SlotOption], str | None]:
    brands, combination_files = brands or {}, combination_files or {}
    first = compound.split()[0] if compound.strip() else "the compound"
    options: list[SlotOption] = []
    if candidate.get("value") not in (None, ""):
        quote = str(candidate.get("quote") or "")
        kind: Literal["client", "literature"] = "literature" if candidate.get("file") in literature else "client"
        why = _another(quote, compound, brands)
        if not why and (got := combination_files.get(str(candidate.get("file") or ""))):
            why = f"another product's value (the file is {got[0]}'s, {first} with {got[1]})"
        options.append(SlotOption(
            id=FILE, value=candidate["value"], unit=str(candidate.get("unit") or ""), kind=kind,
            source=_file_source(candidate) or "the client's files", quote=quote, offered=not why, why_not=why,
            note=_salt_note(candidate)))
    product_specific = not _verifier_checks(slot)
    differs = (verdict or {}).get("outcome") == "differs"
    for n, c in enumerate((verdict or {}).get("public") or (), start=1):
        text = " ".join(str(c.get(k) or "") for k in ("source", "quote"))
        if another := _another(text, compound, brands):
            why = another
        elif product_specific:
            why = "a product-specific slot: the client's value stands (decision 5)"
        elif c.get("within") is None:
            why = "not compared with the candidate: " + "; ".join(c.get("flags") or ()) if c.get("flags") else "not compared"
        elif c.get("within"):
            why = "agrees with the file's value"
        elif not differs:
            why = "the slot matched on another public value"
        else:
            why = ""
        conditions = ", ".join(f"{k} {v}" for k, v in (c.get("conditions") or {}).items())
        options.append(SlotOption(
            id=f"public-{n}", value=c["value"], unit=str(c.get("unit") or ""), kind="public", source=str(c.get("source") or ""),
            url=str(c.get("url") or ""), doi=str(c.get("doi") or ""), quote=str(c.get("quote") or ""), within=c.get("within"),
            offered=not why, why_not=why, note=conditions))
    offered = [o for o in options if o.offered]
    suggested = next((o.id for o in offered if o.id == FILE), None)
    if suggested is None and len(offered) == 1:
        suggested = offered[0].id
    return options, suggested


def _verdicts(store: DataRoomStore, block: str, candidates_at: str) -> dict[str, dict[str, Any]]:
    got = store.slot_verdicts(block)
    if not got or got.get("candidates_at") != candidates_at:   # verdicts on an earlier run's candidates: stale
        return {}
    return {v["slot_id"]: v for v in got.get("verdicts", ())}


def compound_name(store: DataRoomStore) -> str:
    """The drug's name as the brief gives it ("" before Start)."""
    from modeler_project.brief import ProjectBrief

    version = store.ws.latest(ArtifactKind.BRIEF, "main")
    return ProjectBrief.from_content(version.content).drug_name or "" if version else ""


def _item_id(slot_id: str, target: str, option: SlotOption) -> str:
    """The evidence id a choice gives: from what is chosen (never the option's place in the list, which a new check may
    change), so the same value from the same source is the same item."""
    content = {"slot": slot_id, "target": target, "kind": option.kind, "value": option.value, "unit": option.unit,
               "source": option.source, "url": option.url, "doi": option.doi, "quote": option.quote}
    return f"{EVIDENCE_PREFIX}-{hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[:12]}"


def _accepted(store: DataRoomStore) -> dict[str, EvidenceItem]:
    """The slot review's evidence items that stand (accepted), by id."""
    from modeler_project import evidence_register

    return {i.id: i for i in evidence_register.items(store.ws)
            if i.id.startswith(EVIDENCE_PREFIX) and i.state is EvidenceState.ACCEPTED}


def _study_slot(slot: Slot) -> bool:
    """A slot whose value is the study record's (T43): no CPF id; the dose too (T69)."""
    return slot.building_block in STUDY_BLOCKS and not slot.cpf_keys


def _compared(review: SlotReview) -> SlotOption | None:
    """The value a study slot's row reads against the records: the person's choice, else for the dose the agents' own
    suggestion (T69)."""
    picked = review.chosen if review.chosen != STUDY else None
    if picked is None and review.slot_id == DOSE and review.chosen is None:
        picked = review.suggested
    return next((o for o in review.options if o.id == picked), None) if picked else None


def _study_choice(slot_id: str, option: SlotOption, *, keep: bool = False) -> str:
    """A study slot's room decision: the option and a digest of what it is, so a new run that changes the value (or
    reorders the options) no longer shows it as chosen. `keep`: the study record's value kept against that option."""
    digest = _item_id(slot_id, "study", option).rsplit("-", 1)[-1]
    return f"{STUDY}.{option.id}.{digest}" if keep else f"{option.id}.{digest}"


def _refused(store: DataRoomStore) -> dict[str, list[EvidenceItem]]:
    """The literature values refused at write time (product-specific CPF ids, T43), by the slot they would fill."""
    from modeler_project import evidence_register

    out: dict[str, list[EvidenceItem]] = {}
    for i in evidence_register.items(store.ws):
        if evidence_register.REFUSED in i.flags and (slot := slot_catalog.for_id(i.target)) is not None:
            out.setdefault(slot.id, []).append(i)
    return out


def _refused_options(items: list[EvidenceItem]) -> list[SlotOption]:
    return [SlotOption(id=f"refused-{n}", value=i.value if isinstance(i.value, float | str) else str(i.value),
                       unit=i.unit or "", kind="literature", source=i.source.title or i.source.locator or "literature",
                       url=i.source.url or "", doi=i.source.doi or "", quote=i.quote, offered=False,
                       why_not=i.decision_reason, note=i.target)
            for n, i in enumerate(items, start=1) if isinstance(i.value, int | float | str)]


def _rows(store: DataRoomStore, records: list[dict[str, Any]] | None = None
          ) -> dict[str, tuple[SlotReview, dict[str, Any]]]:
    """Each reviewed slot's row with the candidate it shows (the last stored for the slot, as shown). With the study
    records the send would write (`study_records`), a study slot's choice is read against them."""
    compound = compound_name(store)
    literature = literature_files_of(store.files())
    brands, combination_files = _room_products(store, compound)
    decisions = store.decisions()
    standing = _accepted(store)
    refused = _refused(store)
    out: dict[str, tuple[SlotReview, dict[str, Any]]] = {}
    for block in BLOCKS:
        stored = store.slot_candidates(block)
        if not stored:
            continue
        verdicts = _verdicts(store, block, str(stored.get("at", "")))
        for candidate in stored.get("candidates", ()):
            try:
                slot = slot_catalog.get(candidate["slot_id"])
            except KeyError:
                continue
            if "pathways" in candidate:    # a scenario (the elimination slot's, T16): settled on Inputs
                if slot.id not in out:
                    out[slot.id] = (SlotReview(slot_id=slot.id, settle_here=False,
                                               settle_note="the elimination pathways are settled on Inputs"), candidate)
                continue
            verdict = verdicts.get(slot.id)
            options, suggested = _options(slot, candidate, verdict, compound, literature, brands, combination_files)
            options += _refused_options(refused.get(slot.id, []))
            if _study_slot(slot):
                out[slot.id] = (_study_row(slot, candidate, verdict, options, suggested, decisions.get(PREFIX + slot.id),
                                           records), candidate)
                continue
            target = _cpf_id(slot)
            # the choice shown is the value that stands in the CPF from this review, matched by what it is: a choice whose
            # item was since rejected (on Inputs, or by a later choice) is not shown; one no longer offered (another product's,
            # found since) stays shown as chosen with why it is not offered, so the person sees what the CPF holds
            chosen = next((o for o in options if target and _item_id(slot.id, target, o) in standing), None)
            decision = decisions.get(PREFIX + slot.id) if chosen else None
            item = standing[_item_id(slot.id, target, chosen)] if chosen and target else None
            out[slot.id] = (SlotReview(
                slot_id=slot.id, outcome=(verdict or {}).get("outcome", ""),
                reason=(verdict or {}).get("reason") or str(candidate.get("reason") or ""),
                check=(verdict or {}).get("check", ""), flags=tuple((verdict or {}).get("flags") or ()),
                options=tuple(options), suggested=suggested, settle_here=target is not None,
                settle_note="" if target else "not one CPF value (a family, or the study's): settled on Inputs",
                chosen=chosen.id if chosen else None, chosen_by=(item.decided_by or "") if item else "",
                chosen_at=item.decided_at.isoformat() if item and item.decided_at else "",
                chosen_reason=decision.get("reason", "") if decision else "", lands="cpf" if target else ""), candidate)
    for slot_id, items in refused.items():     # a refused literature value with no candidate: shown on its own row
        if slot_id not in out:
            out[slot_id] = (SlotReview(slot_id=slot_id, options=tuple(_refused_options(items)), settle_here=False,
                                       settle_note="the client's own product's value: settled on Inputs"), {})
    return out


def _study_row(slot: Slot, candidate: dict[str, Any], verdict: dict[str, Any] | None, options: list[SlotOption],
               suggested: str | None, decision: dict[str, str] | None, records: list[dict[str, Any]] | None) -> SlotReview:
    """A study slot's row: its choice is the person's room decision (`slot:<id>`), read against the study records."""
    made = (decision or {}).get("chosen", "")
    chosen: str | None = None
    kept = next((o for o in options if made == _study_choice(slot.id, o, keep=True)), None)
    if kept is not None:          # the study record kept against this value: a new candidate asks again
        chosen = STUDY
    else:
        chosen = next((o.id for o in options if o.offered and _study_choice(slot.id, o) == made), None)
    option = next((o for o in options if o.id == (chosen or (suggested if slot.id == DOSE and chosen is None else None))), None)
    study = tuple(_study_values(slot, option, records)) if option is not None and records is not None else ()
    differs = _differs(study)
    return SlotReview(
        slot_id=slot.id, outcome=(verdict or {}).get("outcome", ""),
        reason=(verdict or {}).get("reason") or str(candidate.get("reason") or ""), check=(verdict or {}).get("check", ""),
        flags=tuple((verdict or {}).get("flags") or ()), options=tuple(options), suggested=suggested, settle_here=True,
        settle_note="the study's value (per arm): your choice is your room decision; the study record is read beside it",
        chosen=chosen, chosen_by=(decision or {}).get("by", "") if chosen else "",
        chosen_at=(decision or {}).get("at", "") if chosen else "",
        chosen_reason=(decision or {}).get("reason", "") if chosen else "", lands="decision", study=study,
        study_differs=differs)


# --- the study record beside a study slot's choice (T43) -----------------------------------------------------------------

_MEAL_KINDS = {"high_fat_breakfast": "high-fat", "standard": "standard"}     # the slot's kinds, as the meal templates read


def _meal_kind_of(template: str) -> str:
    low = template.lower()
    return "high_fat_breakfast" if "high-fat" in low or "high fat" in low else "standard" if "standard" in low else low


def _in(unit: str, per: str) -> float | None:
    """A time unit's factor to minutes ("min") or hours ("h"); None for a unit code cannot read."""
    from pbpk_domain.units import UnitError, minutes_per

    try:
        factor = minutes_per(unit or per)
    except UnitError:
        return None
    return factor if per == "min" else factor / 60


def _held(slot: Slot, record: dict[str, Any]) -> tuple[bool, float | str | None]:
    """(whether the record holds the slot's value, the value: None for "none" where the arm has none)."""
    route, oral = record.get("route"), record.get("route") == "oral"
    demographics = record.get("demographics") or {}
    meals = record.get("meals") or []
    match slot.id:
        case "administration.route":
            return True, route
        case "administration.infusion_time":
            return route == "iv_infusion", record.get("infusion_time_min")
        case "administration.number_of_doses":
            return True, 1.0 if record.get("design", "SD") == "SD" else record.get("n_doses")
        case "administration.dosing_interval":
            return record.get("design") == "MD", record.get("dosing_interval_h")
        case "events.meal_kind":
            return oral, (_meal_kind_of(str(meals[0].get("template") or meals[0].get("name") or "")) if meals else None)
        case "events.meal_time":
            return oral, (", ".join(f"{m['time_h']:g}" for m in meals) if meals else None)
        case "events.coadministered_drug":
            return True, record.get("co_medication") or None
        case "individual.population":
            return bool(demographics), demographics.get("population")
        case "individual.proportion_of_females":
            sex = demographics.get("sex")
            return sex in ("MALE", "FEMALE"), 100.0 if sex == "FEMALE" else 0.0
        case "individual.age":
            return bool(demographics), demographics.get("age_years")
        case "individual.weight":
            return bool(demographics), demographics.get("weight_kg")
        case "individual.height":
            return bool(demographics), demographics.get("height_cm")
        case "administration.dose":
            # the dose PK-Sim is given, the free base's in mg; a dose per kg of body weight is not compared
            return not record.get("dose_per_kg"), record.get("dose_mg")
    return False, None     # species, ethnicity, number of subjects, the co-drug's dose and start: not on the record


def _within(slot: Slot, chosen: float, held: float) -> bool:
    """The slot's check (the catalog's kind and tolerance) of the chosen value against the record's, as the verifier
    compares a candidate with a public value (`modeler_agents.slots.verify.within`); exact when the slot has none."""
    c, eps = slot.check, 1e-9
    if c.kind == "relative" and c.tolerance is not None:
        return abs(chosen - held) <= c.tolerance * abs(held) + eps
    if c.kind == "absolute" and c.tolerance is not None:
        return abs(chosen - held) <= c.tolerance + eps
    if c.kind == "fold" and c.tolerance is not None and chosen > 0 and held > 0:
        return max(chosen, held) / min(chosen, held) <= c.tolerance + eps
    return abs(chosen - held) <= eps * max(1.0, abs(held))


def _same(slot: Slot, option: SlotOption, value: float | str | None) -> bool:
    chosen = option.value
    if slot.id == "events.meal_time":
        times = {float(t) for t in str(value or "").split(", ") if t}
        factor = _in(option.unit, "h")
        return (isinstance(chosen, int | float) and factor is not None
                and any(_within(slot, float(chosen) * factor, t) for t in times))
    if slot.id == "events.coadministered_drug":
        return bool(value) and str(chosen).strip().lower() in str(value).lower()
    if isinstance(chosen, int | float) and isinstance(value, int | float):
        per = {"administration.infusion_time": "min", "administration.dosing_interval": "h"}.get(slot.id)
        factor = _in(option.unit, per) if per else 1.0
        if factor is None:
            return False
        got = float(chosen) * factor
        return _within(slot, got, float(value))
    if slot.id == "events.meal_kind":
        return str(chosen).lower() == str(value or "").lower()
    return str(chosen).strip().lower() == str(value or "").strip().lower()


# the units the record holds an individual's values in (PK-Sim's OriginData: year(s), kg, cm); a choice in another unit is
# not compared (the agent takes only these, T41)
_RECORD_UNITS = {"individual.age": ("y", "yr", "yrs", "year", "years", "year(s)"), "individual.weight": ("kg",),
                 "individual.height": ("cm",), DOSE: ("mg",)}


def _study_values(slot: Slot, option: SlotOption, records: list[dict[str, Any]]) -> list[StudyValue]:
    """Each arm's record beside the accepted value. Where only some arms have the thing (a meal, a co-administered drug:
    a fed and a fasted arm, a DDI and a control arm), an arm without it is shown, not counted as differing, unless no arm
    has it at all; a woman-only or man-only choice is compared with the individual's sex, a mixed share is not."""
    if slot.id == "individual.proportion_of_females" and option.value not in (0, 0.0, 100, 100.0):
        return []
    if slot.id in _RECORD_UNITS and option.unit and option.unit.strip().lower() not in _RECORD_UNITS[slot.id]:
        return []
    presence = slot.id in ("events.meal_kind", "events.meal_time", "events.coadministered_drug")
    rows: list[tuple[str, float | str | None, bool]] = []
    for record in records:
        held, value = _held(slot, record)
        if held and (value is not None or presence):     # a value the record does not carry is not compared (Inputs)
            rows.append((str(record.get("study_id", "")), value, value is not None and _same(slot, option, value)))
    anyone = any(v is not None for _, v, _ in rows)
    out = []
    for arm, value, same in rows:
        shown = "none" if value is None else (_MEAL_KINDS.get(str(value), _shown(value)) if slot.id == "events.meal_kind"
                                              else _shown(value))
        differs = not same and (value is not None or not presence or not anyone)
        out.append(StudyValue(arm=arm, value=shown, differs=differs))
    return out


def _differs(study: tuple[StudyValue, ...]) -> bool:
    return any(v.differs for v in study)


def study_records(store: DataRoomStore, *, hidden: BlindedSources | None) -> list[dict[str, Any]]:
    """The study records the send would write now, one per arm (none for a study the send is blocked on). `hidden`: what
    D-15 withholds now (`deps.blinded_sources`), passed to the send's plan, so a blinded study's arms are not among them
    and no study slot shows "differs" for one (T61)."""
    from modeler_project.dataroom import room_view
    from modeler_project.dataroom.publish import plan_publication

    plan = plan_publication(room_view(store), by="slot-review", ws=store.ws, study_guard=False, hidden=hidden)
    return [dict(d.study) for d in plan.datasets]


def study_differences(store: DataRoomStore, records: list[dict[str, Any]], *, withheld: RoomWithheld | None = None
                      ) -> list[str]:
    """What blocks the send (T43): each study slot whose accepted value an arm's study record does not hold, with both.
    A value chosen from a file D-15 withholds now (`withheld`) no longer stands: it neither blocks nor is said (T62)."""
    out = []
    for slot_id, (review, candidate) in _rows(store, records).items():
        if not review.study_differs or (option := _compared(review)) is None:
            continue
        if withheld and option.id == FILE and withheld.file(candidate_file(store, candidate)):
            continue
        label = slot_catalog.get(slot_id).label
        arms = "; ".join(f"{v.arm}: {v.value}" for v in review.study if v.differs)
        how = "was accepted in the slot review" if review.chosen else "is what the slot agents read (the slot review)"
        out.append(f"{label}: {_shown(option.value)} {option.unit}".rstrip() + f" {how}, the study "
                   f"record says {arms}: keep the study record's value in the review, or change the study")
    return out


def candidate_file(store: DataRoomStore, candidate: dict[str, Any]) -> str | None:
    """The sha256 of the room file a candidate was read from (by its path or name), None for none."""
    return next((f.sha256 for f in store.files() if candidate.get("file") in (f.path, f.name) and not f.duplicate_of), None)


def reviews_with_files(store: DataRoomStore, records: list[dict[str, Any]] | None = None
                       ) -> dict[str, tuple[SlotReview, str | None]]:
    """`reviews`, each with the sha256 of the room file its candidate was read from (D-15 withholds a withheld file's)."""
    return {k: (v[0], candidate_file(store, v[1])) for k, v in _rows(store, records).items()}


def reviews(store: DataRoomStore, records: list[dict[str, Any]] | None = None) -> dict[str, SlotReview]:
    """The review row of every slot a slot agent filled, by slot id; with the study records (`study_records`), a study
    slot's choice is shown beside them."""
    return {k: v[0] for k, v in _rows(store, records).items()}


def _evidence(slot: Slot, target: str, option: SlotOption, candidate: dict[str, Any], store: DataRoomStore, *, by: str,
              reason: str) -> EvidenceItem:
    """The chosen value as an evidence item with its own source (ICH M15): the client's file and page, else the public
    source's URL or DOI."""
    item_id = _item_id(slot.id, target, option)
    note = f"chosen in the Data room review by {by}" + (f": {reason}" if reason else "")
    if option.note:
        note += f" ({option.note})"
    if option.kind == "public":
        database = option.source.lower().startswith(("pubchem", "chembl", "drugbank"))
        return EvidenceItem(
            id=item_id, target=target, value=option.value, unit=option.unit or None,
            source_type=SourceType.DATABASE if database else SourceType.PUBLICATION,
            source=SourceRef(title=option.source, url=option.url or None, doi=option.doi or None), quote=option.quote,
            provider="LITERATURE", proposed_by=by, note=note)
    sha = candidate_file(store, candidate)
    page = str(candidate.get("page") or "")
    salt = bool(option.note) and candidate.get("stated_form") == "salt"
    return EvidenceItem(
        id=item_id, target=target, value=option.value, unit=option.unit or None,
        source_type=SourceType.PUBLICATION if option.kind == "literature" else SourceType.CLIENT_REPORT,
        source=SourceRef(doc_sha256=sha, page=int(page) if page.isdigit() else None, locator=page,
                         title=str(candidate.get("file") or "")),
        quote=option.quote, extraction=Extraction.COMPUTED if salt else Extraction.TEXT,
        conditions={"form": "free base"} if slot.salt_sensitive else {},
        provider="LITERATURE" if option.kind == "literature" else "CLIENT", proposed_by=by, note=note)


def _choose_study(store: DataRoomStore, review: SlotReview, option_id: str, *, by: str, why: str,
                  records: list[dict[str, Any]] | None, hidden: BlindedSources | None) -> dict[str, str]:
    """A study slot's choice (T43): the person's room decision only, never the CPF. `STUDY` keeps the study record's
    value (the send's guard is then settled), with the person's reason."""
    if option_id == STUDY:
        if not why:
            raise ReviewError("say why the study record's value stands")
        differing = _rows(store, study_records(store, hidden=hidden) if records is None else records).get(review.slot_id)
        if differing is None or not differing[0].study_differs or (option := _compared(differing[0])) is None:
            raise ReviewError("no accepted value differs from the study record: nothing to keep")
        return store.decide(PREFIX + review.slot_id, _study_choice(review.slot_id, option, keep=True), by=by, reason=why)
    option = next((o for o in review.options if o.id == option_id), None)
    if option is None:
        raise ReviewError("the slot offers no such value")
    if not option.offered:
        raise ReviewError(f"this value is not offered: {option.why_not}")
    if review.suggested and option_id != review.suggested and not why:
        raise ReviewError("say why you chose another value than the one suggested")
    return store.decide(PREFIX + review.slot_id, _study_choice(review.slot_id, option), by=by, reason=why)


def choose(store: DataRoomStore, slot_id: str, option_id: str, *, by: str, reason: str = "",
           records: list[dict[str, Any]] | None = None, hidden: BlindedSources | None = None) -> EvidenceItem | dict[str, str]:
    """A person's choice for a slot, written to the CPF as theirs and recorded as their room decision (see the module
    docstring); a study slot's is the room decision only (its row). ReviewError when the choice cannot be taken; nothing
    is written then. One choice at a time per project: two at once would each reject the other's value. `records`: the
    study records to keep a study slot's against (default: what the send would write now, `study_records`, under
    `hidden`, what D-15 withholds now)."""
    from modeler_project import evidence_register
    from modeler_project.evidence import assess
    from modeler_project.inputs import refresh_inputs

    ws, why = store.ws, reason.strip()
    with ws.editing(ArtifactKind.EVIDENCE, "slot-review"):
        row = _rows(store).get(slot_id)          # read under the lock: what the person chose from, as it stands now
        if row is None:
            raise ReviewError("no candidate for this slot in the room")
        review, candidate = row
        if not review.settle_here:
            raise ReviewError(review.settle_note)
        if review.lands == "decision":
            return _choose_study(store, review, option_id, by=by, why=why, records=records, hidden=hidden)
        option = next((o for o in review.options if o.id == option_id), None)
        if option is None:
            raise ReviewError("the slot offers no such value")
        if not option.offered:
            raise ReviewError(f"this value is not offered: {option.why_not}")
        if review.suggested and option_id != review.suggested and not why:
            raise ReviewError("say why you chose another value than the one suggested")
        slot = slot_catalog.get(slot_id)
        target = _cpf_id(slot)
        assert target is not None   # settle_here
        item = _evidence(slot, target, option, candidate, store, by=by, reason=why)
        unitless = isinstance(option.value, int | float) and not option.unit
        if isinstance(option.value, int | float) and not unitless and assess(item).value_pksim is None:
            raise ReviewError(f"{_shown(option.value)} {option.unit} cannot be converted by code to the unit PK-Sim stores "
                              f"{slot.label} in ({slot.unit or 'its own'}): settle it on Inputs")
        words = (f"{_shown(option.value)} {option.unit}".strip() + f" ({option.source})")
        accepted = f"chosen in the Data room review: {slot.label} = {words}" + (f"; {why}" if why else "")
        held = ws.latest(ArtifactKind.EVIDENCE, item.id)
        if held is None:
            evidence_register.propose(ws, item, actor=by, value_in_quote=None if option.note else bool(option.quote) or None)
        if held is None or EvidenceItem.from_content(held.content).state is not EvidenceState.ACCEPTED:
            evidence_register.decide(ws, item.id, state=EvidenceState.ACCEPTED, reason=accepted, by=by,
                                     value_pksim=float(option.value) if unitless else None)  # type: ignore[arg-type]
        # the person picked one value: every other standing value of this CPF id is not chosen (never averaged, never
        # kept beside it), so the CPF holds theirs
        canonical = parameters.canonical(target)
        for other in evidence_register.items(ws):
            if (other.id != item.id and parameters.canonical(other.target) == canonical
                    and other.state is not EvidenceState.REJECTED):
                evidence_register.decide(ws, other.id, state=EvidenceState.REJECTED, by=by,
                                         reason=f"not chosen: {by} took {words} for {slot.label} in the Data room review")
        store.decide(PREFIX + slot_id, option_id, by=by, reason=why)
    refresh_inputs(ws, by=by)
    return EvidenceItem.from_content(ws.latest(ArtifactKind.EVIDENCE, item.id).content)  # type: ignore[union-attr]


__all__ = ["BLOCKS", "EVIDENCE_PREFIX", "FILE", "PREFIX", "STUDY", "STUDY_BLOCKS", "ReviewError", "SlotOption", "SlotReview",
           "StudyValue", "choose", "combination_brands", "compound_name", "other_product", "reviews", "study_differences",
           "study_records"]
