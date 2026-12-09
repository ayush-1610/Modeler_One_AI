"""The room as the review queue (T17; plan 2026-12-05 slot-first Data room, decisions 3, 5 and 7; P6's decision path).

Per slot the slot agents filled (`DataRoomStore.put_slot_candidates`, T14/T16), the person sees the candidate from the
client's files and, beside it, what the verifier (T15, with T38's public lookups) found: ``matched`` (one value),
``differs`` (both values, both sources), ``not_found``, ``not_checked`` or ``unavailable``. The person only confirms:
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
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from modeler_project.artifacts import ArtifactKind
from modeler_project.dataroom.publish import literature_files_of
from modeler_project.dataroom.store import DataRoomStore
from modeler_project.evidence import EvidenceItem, EvidenceState, Extraction, SourceRef, SourceType
from pbpk_domain import parameters
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

BLOCKS = ("compound", "adme")              # the blocks a slot agent fills (T14, T16)
VERIFIED = ("compound", "adme")            # the blocks the verifier checks against public sources (T15 `BLOCKS`)
PREFIX = "slot:"                           # a slot choice's room decision id
EVIDENCE_PREFIX = "ev-sr"                  # the evidence ids a slot choice gives (never "ev-dr": a send does not supersede it)
FILE = "file"                              # the option of the candidate from the client's files
Outcome = Literal["matched", "differs", "not_found", "not_checked", "unavailable", ""]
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
    kind: Literal["client", "literature", "public"]
    source: str                            # as a person cites it: the file and page, or the public source
    url: str = ""
    doi: str = ""
    quote: str = ""
    within: bool | None = None             # a public value: within the slot's check of the candidate (None: not compared)
    offered: bool = True
    why_not: str = ""                      # when not offered: why (product-specific, another product's, agrees)
    note: str = ""                         # what qualifies the value (the salt stated, the conditions)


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
             literature: set[str]) -> tuple[list[SlotOption], str | None]:
    options: list[SlotOption] = []
    if candidate.get("value") not in (None, ""):
        quote = str(candidate.get("quote") or "")
        kind: Literal["client", "literature"] = "literature" if candidate.get("file") in literature else "client"
        other = other_product(quote, compound)
        options.append(SlotOption(
            id=FILE, value=candidate["value"], unit=str(candidate.get("unit") or ""), kind=kind,
            source=_file_source(candidate) or "the client's files", quote=quote, offered=other is None,
            why_not=f"another product's value (it is stated for {compound.split()[0]} with {other})" if other else "",
            note=_salt_note(candidate)))
    product_specific = not _verifier_checks(slot)
    differs = (verdict or {}).get("outcome") == "differs"
    for n, c in enumerate((verdict or {}).get("public") or (), start=1):
        text = " ".join(str(c.get(k) or "") for k in ("source", "quote"))
        other = other_product(text, compound)
        if other:
            why = f"another product's value (it is stated for {compound.split()[0]} with {other})"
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


def _rows(store: DataRoomStore) -> dict[str, tuple[SlotReview, dict[str, Any]]]:
    """Each reviewed slot's row with the candidate it shows (the last stored for the slot, as shown)."""
    compound = compound_name(store)
    literature = literature_files_of(store.files())
    decisions = store.decisions()
    standing = _accepted(store)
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
            options, suggested = _options(slot, candidate, verdict, compound, literature)
            target = _cpf_id(slot)
            # the choice shown is the value that stands in the CPF from this review, matched by what it is: a choice whose
            # item was since rejected (on Inputs, or by a later choice) or whose value is no longer offered is not shown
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
                chosen_reason=decision.get("reason", "") if decision else ""), candidate)
    return out


def reviews(store: DataRoomStore) -> dict[str, SlotReview]:
    """The review row of every slot a slot agent filled, by slot id."""
    return {k: v[0] for k, v in _rows(store).items()}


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
    sha = next((f.sha256 for f in store.files() if candidate.get("file") in (f.path, f.name) and not f.duplicate_of), None)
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


def choose(store: DataRoomStore, slot_id: str, option_id: str, *, by: str, reason: str = "") -> EvidenceItem:
    """A person's choice for a slot, written to the CPF as theirs and recorded as their room decision (see the module
    docstring). ReviewError when the choice cannot be taken; nothing is written then. One choice at a time per project:
    two at once would each reject the other's value."""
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


__all__ = ["BLOCKS", "EVIDENCE_PREFIX", "FILE", "PREFIX", "ReviewError", "SlotOption", "SlotReview", "choose",
           "compound_name", "other_product", "reviews"]
