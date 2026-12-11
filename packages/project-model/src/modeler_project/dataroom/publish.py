"""Send to the model (plan 2026-11-21 v2 §4, §5 step 9; plan 2026-11-24 §7, phase 4): the Data room's confirmed inputs
land in the stores the rest of the platform reads, each with its source, so Review & sign, Run and the reports work
unchanged.

- every compound input with a value (CPF id) and each product's release (form.<name>.type Weibull and its t50, shape
  and lag, fitted by code to the chosen profile) become evidence items, proposed and accepted under the publication;
- every study arm's mean profile in the chosen analysis set becomes an observed dataset (arithmetic mean ± SD and the
  geometric mean, N per time), its study record the arm's design, route, dose, water, food state, meals and individual.

Where each item is from (ICH M15), never a guess:
- a value read from the client's files: CLIENT_REPORT, provider CLIENT, its file, place and quote; one that only the
  delivery's literature or label files give: PUBLICATION, provider LITERATURE, the file as its citation;
- a value a person entered: ASSUMPTION, entered by hand (MANUAL), the person's reason in the note;
- a pH by convention (D4): ASSUMPTION, labelled "by convention, not stated (confirmed by …)", never the sponsor's;
- a release fitted by code: CLIENT_FILE, COMPUTED, with the profile, the fit function and its version, the equation and
  the engine check, as `modeler_project.dissolution_register` records them; a profile a Weibull curve does not
  describe (a plateau, a very rapid release) says so in its note (the SME decides: dissolution_similarity / MS-01);
- each dataset: its concentration file and place (`RoomStudy.sources`), and the analyte and matrix the files state.

What each arm's study record says:
- food state: the arm's own (its definition's words, else the study's statement), the condition at dosing; meals
  (`_place_meals`): one at or before the dose is the fed condition's and goes only on the fed arms; one after the dose
  is every arm's day and goes on every arm, fasted ones too, unless an arm's own definition ties it to that arm; a meal
  no rule places (a meal before the dose and no fed arm, a fed arm with meals only after the dose, meals with no time,
  fed arms naming different meals) blocks the send with what to decide. Every meal of a study takes the study's one
  meal decision's template (a known gap: a fed breakfast and later standard meals share it);
- route, arm by arm (`dataroom.administration`, G1 2026-11-29): the arm's own words (its treatment, meaning, product
  and dosage form), else the study's route fact when it names one route. An IV arm goes with its infusion time as
  written ("over 2 h", "a 30-minute infusion"), as a bolus when the words say so, else with the dosing data's start
  and end times (CDISC EX's EXSTDTC and EXENDTC) or the time a person entered in the room (asked through a data
  request, never guessed); it has no formulation, food, meals or water. A co-medicated arm goes with its co-medication
  (`co_medication`: the split classes it DDI, never fitted). A route the
  words do not settle (the study names IV and oral and the arm neither; the arm and the study disagree) blocks; one
  not stated at all is sent as oral, and said. Each arm's dose is its own where its words state one, else the study's,
  converted to mg from its unit (g, µg; per kg kept as per kg); a unit outside the mass table blocks;
- design: single dose; a multiple-dose study blocks ("the model is built from single-dose data"): its profiles are per
  day from each day's dose, and the regimen is free text, so no dose interval or count is mapped by guess;
- formulation (an oral arm): an immediate-release tablet (a capsule when the files say so) with its Weibull release; an
  oral solution or suspension its words name (a syrup is a solution) as PK-Sim's Dissolved formulation, with no release
  to fit; a product with neither blocks (its data request asks for its dissolution); a modified-release product blocks
  (the MS-01 split classes it apart, PO-MR);
- individual: the population and sex chosen in the room, the age (and its range), weight and height of the demographics
  table, else as the synopsis states them; with no age stated the individual is left to Inputs (D-29: no silent
  30-year-old) and the note names the population and sex chosen; water not given is said, never filled in silently.

`plan_publication` builds and checks everything and writes nothing; `publish` writes it. Nothing is published while a
decision it depends on waits, an input it needs is Missing, or a study's arms are already in the project through
Delivery or Inputs (nothing is loaded twice): the plan lists what blocks it.

Sending again (R3): an item's id follows what is sent (its target or study and its content; never a chip's box or
text), so the same content is skipped (idempotent). A new item for a target or study the room sent before replaces the
earlier one: the earlier Data room item is rejected, "superseded by publication <id>", through the registers' own
decide functions (audited), so the latest publication is what Inputs and the model read. An item superseded earlier is
accepted again when a later send carries it again; one a person rejected elsewhere stays rejected (said in the notes).

What a send rested on (`publication_basis`) is kept, one file per publication, at
`<root>/<tenant>/projects/<project>/dataroom/publications/<publication id>.json` (`DataRoomStore.put_publication`), for
the plan and the MAP to read. Its shape (`publication_record`; format "dataroom-publication/1"):

    {"format": "dataroom-publication/1",
     "id": "pub-20261124T101500Z-3fa2c1",          # pub-<UTC time>-<6 random hex>
     "at": "2026-11-24T10:15:00+00:00", "by": "<user id>", "reason": "<why sent now>",
     "signature_id": "<Part 11 signature id>",     # "" when written without one
     "signed_record_sha256": "<sha256 of the record the signature covers>",
     "intent": "<the press it answers>" | "",      # T70: a request sent again with it is answered with this send
     "by_name": "<who sent it, as signed>", "manifestation": "<the signature as printed>",   # T70 on; "" before
     "basis_sha256": "<sha256 of `basis`, canonical JSON: sort_keys, separators (',', ':'), UTF-8>",
     "basis": {
        "format": "dataroom-publication-basis/4",     # /2 added "room_basis", /3 "blinded_studies", /4 "readings"
        "rules": "<the Data room rules' label and version>",
        "question": {"card": <QuestionCard as JSON> | null, "confirmed": bool, "confirmed_by": str, "confirmed_at": str},
        "applications": null | {"chosen": "<option id, e.g. pbbm_bridging_vbe+food_effect>", "by_person": bool,
                                "ids": [...], "labels": [...], "reason": str, "by": str, "at": str},
        "decisions": [{"id", "title", "chosen", "option", "suggested", "by_person": bool, "reason", "by", "at"}],
        "open_requests": [{"id", "area", "title", "why", "wording", "checklist", "input"}],      # status "open" only
        "nca_differ": [{"study_id", "subject", "period", "treatment", "metric", "difference_percent", "client"}],
        "nca_reproduction": [{"study_id", "settings": {"integration", "time_basis", "blq", "lambda_z"}, "told_apart",
                              "not_told", "compared", "passed", "explained", "investigate", "differ", "tiers",
                              "summary"}],                                   # `model.NcaReproduction` as JSON
        "blq": [{"study_id", "lloq", "unit", "analysis_set", "arithmetic_mean", "geometric_mean"}],
        "blinded_studies": int,      # studies D-15 withheld at the send: none of their NCA, BLQ or decisions above (T61)
        "notes": ["<each non-blocking remark of the plan: the fed meal not given to a fasted arm, water not stated, …>"],
        "room_basis": <modeler_project.room_basis.RoomBasis as JSON> | null,    # what the brief, plan, MAP and VBE read
        "readings": {"<file sha256>": "<reading id, e.g. r001>" | "extraction:<agent>"}},   # T79: what each extraction
                                                                    # rests on: its frozen reading, or no reading
     "evidence": [{"id", "target", "value", "unit", "source_type", "provider", "extraction", "note"}],
     "datasets": [{"id", "study_id", "n", "route", "design", "formulation", "food_state", "meals", "water_ml_per_kg",
                   "demographics", "demographics_choice", "analyte", "matrix", "note"}],
     "written": {"evidence": int, "datasets": int, "skipped": int, "superseded": int},
     "superseded": {"evidence": [ids], "datasets": [ids]}}

The Part 11 signature of the send (`modeler_api.dataroom_api.publish_dataroom`) covers the publication id and
`basis_sha256` beside the ids sent.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict

from modeler_project.dataroom import checklist, elimination
from modeler_project.dataroom.administration import (
    DOSE_UNIT_NOT_STATED,
    INFUSION_LABEL,
    NO_ROUTE,
    arm_administration,
    arm_infusion,
    comedication,
    dose_in_mg,
    infusion_key,
)
from modeler_project.dataroom.assemble import (
    MEAL_HIGH_FAT,
    MEAL_STANDARD,
    MEDIA_CONVENTION,
    POPULATION_LABELS,
    WATER_DEFAULT,
    convention_words,
    meal_times,
    release_remark,
    stated_demographic,
)
from modeler_project.dataroom.invitro import named_in
from modeler_project.dataroom.model import (
    Arm,
    Chip,
    DataRoomView,
    DissolutionView,
    FileView,
    InputRow,
    RoomDecision,
    RoomStudy,
    Value,
)
from modeler_project.dataroom.rules import load_rules
from modeler_project.datasets import ObservedDataset, Origin, Series, check_dataset
from modeler_project.evidence import EvidenceItem, EvidenceState, Extraction, SourceRef, SourceType
from modeler_project.workspace import Workspace
from pbpk_domain import parameters

if TYPE_CHECKING:
    from modeler_project.blinded_sources import BlindedSources
    from modeler_project.dataroom.store import DataRoomStore
    from modeler_project.dataroom.withheld import RoomWithheld

SUPERSEDED = "superseded by publication"
FORMAT = "dataroom-publication/1"
BASIS_FORMAT = "dataroom-publication-basis/4"
_LITERATURE_TOPICS = {"literature", "label"}          # as `assemble` tells a literature file (its triage's topics)
_SENT_PREFIXES = ("ev-dr", "ds-dr")                     # the ids "Send to the model" gives


class Publication(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence: tuple[EvidenceItem, ...] = ()
    datasets: tuple[ObservedDataset, ...] = ()
    blocked: tuple[str, ...] = ()         # what keeps the publication from being sent, in words
    notes: tuple[str, ...] = ()           # what is sent otherwise than the files might suggest, in words (never blocks)


def _slot_items(ws: Workspace, withheld: RoomWithheld | None = None) -> dict[str, EvidenceItem]:
    """The values a person chose in the slot review (T17) that still stand (their item accepted), by canonical CPF id. A
    choice rejected since (on its slot map row, or on Inputs) no longer keeps a send's value out, nor one read from a file D-15 withholds now
    (`withheld`; T62: values read from a withheld file are not sent, `chosen_since`)."""
    from modeler_project import evidence_register

    return {parameters.canonical(i.target): i for i in evidence_register.items(ws)
            if i.id.startswith("ev-sr") and i.state is EvidenceState.ACCEPTED
            and not (withheld and withheld.file(i.source.doc_sha256))}


def _slot_choices(ws: Workspace, withheld: RoomWithheld | None = None) -> dict[str, str]:
    """`_slot_items`' CPF ids, with who chose each."""
    return {k: i.decided_by or "" for k, i in _slot_items(ws, withheld).items()}


def _same_value(target: str, a: EvidenceItem, b: EvidenceItem) -> bool:
    """Whether two items give one value of `target` (T71): equal in the unit the CPF stores it in, else as written."""
    from pbpk_domain.parameter_units import ConversionError, to_storage_unit

    def raw(item: EvidenceItem) -> tuple[float | str | None, str]:
        value = float(item.value) if isinstance(item.value, int | float) else item.value
        return value, (item.unit or "").strip().lower()

    try:
        conv = [to_storage_unit(target, float(i.value), i.unit) for i in (a, b)
                if isinstance(i.value, int | float)]
    except ConversionError:
        conv = []
    # both in the stored unit, or both as written: never one converted beside one that is not
    (va, ua), (vb, ub) = ((c.value, c.unit or "") for c in conv) if len(conv) == 2 else (raw(a), raw(b))
    if isinstance(va, float) and isinstance(vb, float):
        return ua == ub and math.isclose(va, vb, rel_tol=1e-9, abs_tol=1e-12)
    return (va, ua) == (vb, ub)


def _shown(value: Any, unit: str | None) -> str:
    """A value with its unit, as a person reads it."""
    return f"{value:g} {unit or ''}".strip() if isinstance(value, int | float) else f"{value} {unit or ''}".strip()


def _picked_words(item: EvidenceItem) -> str:
    """A slot review's choice in words: its value, who chose it and where it is from (T71)."""
    where = item.source.title or item.source.url or item.source.doi or ""
    return (f"{_shown(item.value, item.unit)} in the slot review (chosen by {item.decided_by or 'a person'}"
            + (f", from {where}" if where else "") + ")")


def from_data_room(item_id: str) -> bool:
    """Whether an evidence item or dataset was sent from the Data room."""
    return item_id.startswith(_SENT_PREFIXES)


def _digest(content: Any) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                                     default=str).encode("utf-8")).hexdigest()


def _evidence_id(item: EvidenceItem) -> str:
    """What the item sends, never where a chip's box or text fell: the same content is the same id."""
    what = item.model_dump(mode="json", include={"target", "value", "unit", "source_type", "provider", "extraction",
                                                 "conditions", "purpose", "note"})
    return f"ev-dr{_digest([what, item.source.doc_sha256])[:10]}"


def _dataset_id(dataset: ObservedDataset) -> str:
    # the proposals for Inputs are not what is sent: a second send of the same data keeps what a person chose there
    what = dataset.model_dump(mode="json", exclude={"id", "proposed_at", "proposed_by", "state", "decided_by",
                                                    "decision_reason", "flags", "proposed"})
    return f"ds-dr{_digest(what)[:10]}"


def _source(chips: tuple[Chip, ...]) -> tuple[SourceRef, str, Extraction]:
    if not chips:
        return SourceRef(), "", Extraction.COMPUTED
    c = chips[0]
    page = int(c.part[1:]) if re.fullmatch(r"p\d+", c.part) else None
    locator = c.ref or f"{c.part} line {c.line}" + (f" cell {c.cell}" if c.cell else "")
    kind = Extraction.CELL if c.ref else (Extraction.TABLE if c.cell else Extraction.TEXT)
    return SourceRef(doc_sha256=c.sha256 or None, page=page, locator=locator, title=c.file), c.text, kind


def slug(name: str) -> str:
    """A product's CPF formulation name: its words joined ("Exampleamide 100 mg (test)" -> Exampleamide_100_mg_test)."""
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:60] or "product"


def literature_files(view: DataRoomView) -> set[str]:
    """The delivery's literature and label files (by their triage), as `assemble` tells them."""
    return literature_files_of(view.files)


def literature_files_of(files: Iterable[FileView]) -> set[str]:
    """The literature and label files among `files` (by their triage)."""
    return {f.path for f in files if f.triage and set(f.triage.topics) & _LITERATURE_TOPICS}


def _evidence(row: InputRow, target: str, value: float | str, *, by: str, note: str, literature: set[str],
              chips: tuple[Chip, ...] | None = None, convention: str = "", conditions: dict[str, str] | None = None,
              flags: tuple[str, ...] = ()) -> EvidenceItem:
    """One evidence item with its true source (see the module docstring)."""
    chips = row.sources if chips is None else chips
    if row.status == "entered":
        # a person's own value: their reason is its source, and no document stands behind it here
        source_type, provider, extraction = SourceType.ASSUMPTION, "CLIENT", Extraction.MANUAL
        source, quote = SourceRef(title="entered in the Data room", locator=row.label), ""
        note = f"{note}; entered by a person: {row.note}" if row.note else f"{note}; entered by a person"
    elif convention:
        source_type, provider, extraction = SourceType.ASSUMPTION, "CLIENT", Extraction.COMPUTED
        source, quote, _kind = _source(chips)
        note = f"{note}; {convention}"
    else:
        # a client file's chip first: a value the client's files and a label both state is the client's
        ordered = tuple(sorted(chips, key=lambda c: c.file in literature))
        source, quote, kind = _source(ordered)
        if row.status == "calculated":
            source_type, provider, extraction = SourceType.CLIENT_FILE, "CLIENT", Extraction.COMPUTED
        elif ordered and all(c.file in literature for c in ordered):
            source_type, provider, extraction = SourceType.PUBLICATION, "LITERATURE", kind
            source = source.model_copy(update={"title": f"{source.title} (literature in the delivery)"})
        else:
            source_type, provider, extraction = SourceType.CLIENT_REPORT, "CLIENT", kind
    item = EvidenceItem(id="ev-dr", target=target, value=value, unit=row.unit or None, source_type=source_type,
                        source=source, quote=quote, extraction=extraction, provider=provider,  # type: ignore[arg-type]
                        purpose="model_building", proposed_by=by, note=note, conditions=conditions or {}, flags=flags)
    return item.model_copy(update={"id": _evidence_id(item)})


def _fit_record(profile: DissolutionView, convention: RoomDecision | None) -> tuple[dict[str, str], tuple[str, ...]]:
    """The conditions a Weibull evidence item records (as `dissolution_register.propose_release_model` does): the
    profile, the fit function and its version, the equation, the fit's quality, and the engine check; an unconfirmed
    function is flagged so."""
    from pbpk_domain.dissolution import ENGINE_CHECK

    fit = profile.weibull
    medium = profile.medium or "medium not stated"
    if profile.ph_by_convention and profile.ph is not None:
        medium += f" ({convention_words(profile.medium, profile.ph, convention)})"
    elif profile.ph is not None:
        medium += f" (pH {profile.ph:g})"
    conditions = {"profile": f"{profile.product or profile.batch} · batch {profile.batch} · {profile.id}",
                  "medium": medium, "function": str(fit.get("function_version") or ""),
                  "equation": str(fit.get("equation") or ""),
                  "fit": f"n = {fit.get('n_points')} points, RMSE {fit.get('rmse_percent')} %, SE t50 {fit.get('se_t50')}, "
                         f"SE shape {fit.get('se_shape')}"}
    confirmed = bool(fit.get("engine_confirmed"))
    if confirmed:
        conditions["engine check"] = ENGINE_CHECK
    flags = () if confirmed else ("unconfirmed: the Weibull equation is not yet compared with PK-Sim's own release curve",)
    return conditions, flags


# --- the study record, arm by arm -------------------------------------------------------------------------------------

_ORAL = re.compile(r"(?i)\boral(?:ly)?\b|\bper\s*os\b|\bp\.\s?o\.|\bpo\b|by mouth|swallow")
_NOT_ORAL = re.compile(r"(?i)intravenous|\bi\.\s?v\.|\biv\b|infusion|bolus|subcutaneous|intramuscular|inhal|"
                       r"transdermal|topical|rectal|sublingual|buccal|nasal")
_MULTIPLE = re.compile(r"(?i)\bmultiple[- ]dos|\brepeated?[- ]dos|\bonce[- ]daily\b|\btwice[- ]daily\b|"
                       r"\b(?:three|four) times (?:a|per) day\b|\bb\.?i\.?d\b|\bt\.?i\.?d\b|\bq\.?d\b|\bq\d+h\b|"
                       r"\bsteady[- ]state\b")
_SINGLE = re.compile(r"(?i)\bsingle\b")
# a product that is modified release (the split classes it PO-MR; the room fits an immediate-release tablet): its release
# or coating fact's own word ("extended", "delayed" …), or, in its name, definition or dosage form, "… release" or the
# abbreviation ("ER", "XR" …): "a modified formulation" alone is a reformulation, not a release
_MODIFIED_WORD = re.compile(r"(?i)\bextended\b|\bmodified\b|\bdelayed\b|\bsustained\b|\bprolonged\b|\bcontrolled\b|"
                            r"\benteric\b|gastro[- ]?resistant")
_MODIFIED_RELEASE = re.compile(r"(?i)\b(?:extended|modified|delayed|sustained|prolonged|controlled)[- ]release\b|"
                               r"\benteric[- ]coat|gastro[- ]?resistant|(?-i:\b(?:ER|XR|MR|SR|CR|DR|XL)\b)")
_CAPSULE = re.compile(r"(?i)\bcapsules?\b")


def _fact(study: RoomStudy, field: str) -> Value | None:
    return next((v for v in study.facts if v.key.split("[")[0] == field), None)


def _multiple_dose(study: RoomStudy) -> str:
    """Why the study is a multiple-dose one ("" when it is not)."""
    if any(p.code == "MULTIPLE_DOSE" for p in study.problems):
        return "its data have a profile per day"
    for field in ("study.regimen", "study.design"):
        fact = _fact(study, field)
        if fact is not None and _MULTIPLE.search(fact.as_written) and not _SINGLE.search(fact.as_written):
            return f"the files say {fact.as_written!r}"
    return ""


def multiple_dose_block(study: RoomStudy) -> str:
    """The send's block for a multiple-dose study, without the study id ("" when it is not one): one text for the send and
    the MAP's limitation (T48)."""
    why = _multiple_dose(study)
    return f"multiple-dose studies are not sent yet: the model is built from single-dose data ({why})" if why else ""


def _about(key: str, product: str) -> bool:
    subject = key.split("[", 1)[1].rstrip("]") if "[" in key else ""
    return not subject or named_in(subject, [product]) == product or named_in(product, [subject]) == subject


def _product_words(view: DataRoomView, arm: Arm) -> tuple[list[str], list[str]]:
    """What the files say of an arm's product: (its release and coating facts, its name, definition, dosage form and
    name facts); a fact about it, or about no product in particular."""
    release, named = [], [arm.product, arm.meaning]
    for v in view.products:
        field = v.key.split("[")[0]
        if not _about(v.key, arm.product):
            continue
        if field in ("product.release", "product.coating"):
            release.append(v.as_written)
        elif field in ("product.dosage_form", "product.name"):
            named.append(v.as_written)
    return [w for w in release if w], [w for w in named if w]


def _modified_release(view: DataRoomView, arm: Arm) -> str:
    """The words that make an arm's product modified release, as written ("" when none do)."""
    release, named = _product_words(view, arm)
    return next((w for w in release if _MODIFIED_WORD.search(w)), "") or next(
        (w for w in named if _MODIFIED_RELEASE.search(w)), "")


def _meal_kind(text: str) -> str:
    low = text.lower()
    if "high" in low and "fat" in low:
        return "a high-fat meal"
    if re.search(r"standard|low[- ]fat|light|moderate", low):
        return "a standard meal"
    return ""


def _meals(rows: list[InputRow], sid: str) -> tuple[list[dict[str, Any]], str]:
    """The study's meals as PK-Sim meal events (the harvested template the meal decision chose, at each time read, in
    hours after the dose), and why they cannot be read ("" when they can): a meal with no time cannot be given to the
    arms it was served to."""
    meals: list[dict[str, Any]] = []
    for r in rows:
        if r.block == "event" and r.owner == sid:
            if r.value is None:
                return [], (f"{sid}: its meal times could not be read ({r.note}): say when each meal was served, so each "
                            "goes on the arms it was served to")
            for t in re.findall(r"-?\d+(?:\.\d+)?", str(r.value)):
                meals.append({"time_h": float(t), "template": r.name, "name": r.name.split(": ", 1)[-1]})
    return sorted(meals, key=lambda m: m["time_h"]), ""


def _hours(meals: list[dict[str, Any]]) -> str:
    return ", ".join(f"{m['time_h']:g}" for m in meals) + " h"


def _place_meals(sid: str, arms: list[Arm], food: dict[str, str | None], meals: list[dict[str, Any]]
                 ) -> tuple[dict[str, list[dict[str, Any]]], list[str], list[str]]:
    """Each arm's meals, what is said about them, and what keeps them from being placed. "Fasted" is the condition at
    dosing; the protocol's later meals are every arm's day:
    - a meal at or before the dose (time ≤ 0) is the fed condition's: it goes only on the fed arms;
    - a meal after the dose goes on every arm, fasted ones too, unless the files tie it to some arms (an arm's own
      definition names its time): then only on those;
    - a meal before the dose with no fed arm, or a fed arm with meals only after the dose (its fed meal not given), cannot
      be placed: the send is blocked with what to decide."""
    before = [m for m in meals if m["time_h"] <= 0]
    after = [m for m in meals if m["time_h"] > 0]
    own = {a.treatment: set(meal_times(a.meaning) or ()) for a in arms}
    placed: dict[str, list[dict[str, Any]]] = {}
    said: list[str] = []
    blocked: list[str] = []
    if before and not any(food[a.treatment] == "fed" for a in arms):
        blocked.append(f"{sid}: a meal at {_hours(before)}, at or before the dose, is a fed condition's, and no arm is fed: "
                       "decide which arm was dosed fed (its definition), or when the meal was served")
    for arm in arms:
        fed = food[arm.treatment] == "fed"
        if fed and after and not before:
            blocked.append(f"{sid} arm {arm.treatment}: fed, but the meals given are all after the dose ({_hours(after)}): "
                           "say when its fed meal was served (at or before the dose)")
        tied = [m for m in after if not any(m["time_h"] in times for times in own.values())
                or m["time_h"] in own[arm.treatment]]
        placed[arm.treatment] = (before if fed else []) + tied
        if not fed and before:
            said.append(f"{sid} arm {arm.treatment}: fasted at dosing, so the fed condition's meal at {_hours(before)} is "
                        "not given to it" + (f"; the meals after the dose ({_hours(tied)}) are" if tied else ""))
        if len(tied) < len(after):
            said.append(f"{sid} arm {arm.treatment}: the meal at {_hours([m for m in after if m not in tied])} is another "
                        "arm's (its definition names it), not given to this one")
    return placed, said, blocked


def _individual(study: RoomStudy, get: dict[str, InputRow]) -> tuple[dict[str, Any] | None, str, str]:
    """(the study record's demographics, a note, why it blocks). The population and sex chosen in the room go on the
    record with the age (mean and range), weight and height of the demographics table, else as the files state them;
    with no age stated, none (D-29: no silent default) and the note names what was chosen."""
    sid = study.study_id
    population, sex = get.get("Population"), get.get("Gender")
    age, weight, height = get.get("Age"), get.get("Weight"), get.get("Height")
    for row in (age, weight, height):
        if row is not None and row.status == "conflict":
            return None, "", f"{sid}: the files disagree on its {row.name.lower()}: enter the value to use"
    pop = population.value if population and isinstance(population.value, str) and population.value else None
    gender = sex.value if sex and sex.value in ("MALE", "FEMALE") else None
    chosen = f"{POPULATION_LABELS.get(pop, pop) if pop else 'no population'}, {gender.lower() if gender else 'sex not known'}"
    if age is None or not isinstance(age.value, float):
        span = stated_demographic(study, "age").span
        return None, (f"{sid}: no mean age is stated" + (f" (only the range {span[0]:g}–{span[1]:g} years)" if span else "")
                      + f", so the individual chosen here ({chosen}) is not set on the study record: Inputs asks for "
                      "the demographics (D-29); give them there, or choose the healthy adult default"), ""
    if pop is None:
        return None, "", f"{sid}: the population is not chosen"
    if gender is None:
        return None, "", f"{sid}: the individual's sex is not known"
    demographics: dict[str, Any] = {"population": pop, "sex": gender, "age_years": age.value}
    if sex is not None and sex.note:
        demographics["sex_reason"] = sex.note       # the majority, or a person's choice (owner decision (ii), T50)
    if (share := get.get("ProportionOfFemales")) is not None and isinstance(share.value, float | int):
        demographics["proportion_of_females"] = float(share.value)    # the population runs' share; not from the sex
    table = {v.key.rsplit(".", 1)[-1]: v.value for v in study.facts if ".demographics." in v.key}
    span = ((table["age_min"], table["age_max"]) if isinstance(table.get("age_min"), float | int)
            and isinstance(table.get("age_max"), float | int) else stated_demographic(study, "age").span)
    if span and 0 < span[0] < span[1]:
        demographics["age_min"], demographics["age_max"] = float(span[0]), float(span[1])
    if weight and isinstance(weight.value, float):
        demographics["weight_kg"] = weight.value
    if height and isinstance(height.value, float):
        demographics["height_cm"] = height.value
    return demographics, "", ""


def _analyte_matrix(study: RoomStudy, products: list[str]) -> tuple[str, str, list[str]]:
    """The dataset's analyte and matrix as the files state them, and what is said about them. An analyte the files
    name by the drug of the card's products (no metabolite words) is the parent; another is kept as written, so Inputs
    tells it from the modelled compound. A matrix not stated stays plasma, and the note says so."""
    notes = []
    analyte, matrix = "parent", "plasma"
    fact = _fact(study, "study.analyte")
    if fact is not None:
        text = fact.as_written
        drug_words = {w for p in products for w in re.findall(r"[a-z]{4,}", p.lower())} - {
            "tablet", "tablets", "capsule", "capsules", "test", "reference", "product", "formulation", "reformulated",
            "clinical", "commercial", "film", "coated", "oral", "solution", "suspension"}
        metabolite = re.search(r"(?i)metabolite|\bM\d+\b|glucuronide|N-oxide|desmethyl|demethyl|hydroxy", text)
        if metabolite or not (drug_words & set(re.findall(r"[a-z]{4,}", text.lower()))):
            analyte = text
            notes.append(f"the analyte is {text!r} as the files write it")
        else:
            notes.append(f"the analyte as written: {text!r} (the drug: the parent)")
    else:
        notes.append("the analyte is not stated: the parent drug")
    mfact = _fact(study, "study.matrix")
    if mfact is not None:
        matrix = mfact.as_written
    else:
        notes.append("the matrix is not stated: plasma")
    return analyte, matrix, notes


def _dataset_source(study: RoomStudy) -> tuple[SourceRef, str]:
    """The arm's dataset's source: its concentration file and place (a sheet as `Sheet!line`, the template's way, a page
    as its number), and every file it is read from."""
    chips = study.sources
    if not chips:
        return SourceRef(), ""
    first = chips[0]
    sheets = [f"{c.part.split(':', 1)[1]}!{c.line}" for c in chips if c.sha256 == first.sha256 and c.part.startswith("sheet:")]
    page = int(first.part[1:]) if re.fullmatch(r"p\d+", first.part) else None
    locator = "; ".join(sheets) or f"{first.part} from line {first.line}"
    files = list(dict.fromkeys(c.file for c in chips))
    read = "; ".join(f"{c.file} ({c.part}, from line {c.line})" for c in chips)
    return SourceRef(doc_sha256=first.sha256 or None, page=page, locator=locator, title=", ".join(files)), read


def _proposals(view: DataRoomView, sid: str, *, demographics: dict[str, Any] | None, meals: list[dict[str, Any]]
               ) -> dict[str, Any] | None:
    """The room's suggestions for the study's population, sex and meal template that no person chose in the room: each
    a proposal for Inputs (D1), with the option's label, why the room suggests it and its sources. None when none."""
    out: dict[str, Any] = {}
    for key in ("population", "sex", "meal"):
        d = next((x for x in view.decisions if x.id == f"{key}:{sid}"), None)
        if d is None or d.chosen or (not meals if key == "meal" else not demographics):
            continue
        option = next((o for o in d.options if o.id == d.suggested), None)
        value = (MEAL_HIGH_FAT if d.suggested == "high_fat" else MEAL_STANDARD) if key == "meal" else d.suggested
        out[key] = {"value": value, "label": option.label if option else d.suggested, "why": d.why,
                    "sources": [f"{c.file} · {c.part}" + (f", line {c.line}" if c.line else "") for c in d.evidence]}
    return out or None


def _release_proposal(d: RoomDecision | None) -> dict[str, Any] | None:
    """The room's release-model suggestion for a product whose chosen profile levels off, when no person chose it in the
    room: a proposal for Inputs (the owner's D1), with the other model and what it would need. None otherwise."""
    if d is None or d.chosen:
        return None
    option = {o.id: o for o in d.options}
    suggested = option.get(d.suggested)
    other = next((o for o in d.options if o.id != d.suggested), None)
    return {"release_model": {
        "value": d.suggested, "label": suggested.label if suggested else d.suggested,
        "detail": suggested.detail if suggested else "", "why": d.why,
        "sources": [f"{c.file} · {c.part}" + (f", line {c.line}" if c.line else "") for c in d.evidence],
        "other": {"value": other.id, "label": other.label, "detail": other.detail} if other else None}}


def _dataset(study: RoomStudy, arm: Arm, set_name: str, *, view: DataRoomView, rows: list[InputRow], by: str,
             route: str, notes: list[str], words: str = "", infusion_min: float | None = None,
             formulation_name: str | None = None, formulation: str = "", route_note: str = "", food: str = "",
             meals: list[dict[str, Any]] | None = None, comedication: str = "") -> tuple[ObservedDataset | None, str]:
    """One arm's observed dataset and its study record. An oral arm's record has its dosage form (and the CPF
    formulation of a solid one), food state, meals and water; an IV arm's has its infusion time (none: a bolus) and none
    of those."""
    sid, treatment = study.study_id, arm.treatment
    owner = f"{sid} · {treatment}"
    profile = next((p for p in study.profiles if p.treatment == treatment and p.analysis_set == set_name), None)
    if profile is None or profile.n_subjects == 0:
        return None, f"{owner}: no subject of the chosen set has this arm's profile"
    get = {r.name: r for r in rows if r.owner in (sid, owner)}
    dose = get.get("InputDose")
    if dose is None or not isinstance(dose.value, float):
        # T69: a salt's dose no free-base amount can be worked out for is missing, and its row says why
        return None, f"{owner}: the dose is missing" + (f": {dose.note}" if dose is not None and dose.note else "")
    if not dose.unit.strip():
        # T84: never taken as mg
        return None, f"{owner}: the dose unit is not stated: {DOSE_UNIT_NOT_STATED}"
    in_mg = dose_in_mg(dose.value, dose.unit)
    if in_mg is None:
        return None, f"{owner}: the dose's unit {dose.unit!r} is not a mass PK-Sim is given (mg, g, µg, or per kg)"
    dose_mg, per_kg = in_mg
    demographics, individual_note, why = _individual(study, get)
    if why:
        return None, why
    said = [n for n in (route_note, individual_note) if n]
    oral = route == "oral"
    water = get.get("Volume of water/body weight")
    water_ml = water.value if oral and water and isinstance(water.value, float) else None
    if oral and water_ml is None:
        said.append(f"{owner}: " + (water.note if water and water.note else f"the water with the dose is not given: {WATER_DEFAULT}"))
    analyte, matrix, about = _analyte_matrix(study, [p.name for p in (view.question.products if view.question else ())])
    source, read = _dataset_source(study)
    points = profile.points
    times = tuple(p.time_h for p in points)
    arith = tuple(None if (p.mean is None or (p.n_geo == 0 and p.mean == 0)) else p.mean for p in points)
    n = profile.n_subjects
    record: dict[str, Any] = {"study_id": f"{sid}-{treatment}", "n": n, "design": "SD", "crossover": len(study.periods) > 1,
                              "route": route, "dose_mg": dose_mg}
    if per_kg:
        record["dose_per_kg"] = True
    if oral:
        record |= {"formulation": formulation, "formulation_name": formulation_name, "food_state": food,
                   "meals": meals or [], "water_ml_per_kg": water_ml}
    elif route == "iv_infusion":
        record["infusion_time_min"] = infusion_min
    if comedication:
        record["co_medication"] = comedication
    record |= {"demographics": demographics, "statistic": "mean_sd", "n_timepoints": len(times)}
    if study.lloq is not None:
        record["lloq"] = study.lloq
    series = (Series(name="arithmetic mean", statistic="arithmetic_mean", times=times, values=arith,
                     error=tuple(p.sd for p in points), error_kind="SD", n=n,
                     n_at=tuple(p.n for p in points) if len({p.n for p in points}) > 1 else None),
              Series(name="geometric mean", statistic="geometric_mean", times=times, values=tuple(p.geomean for p in points),
                     n=n, n_at=tuple(p.n_geo for p in points) if len({p.n_geo for p in points}) > 1 else None))
    unit = study.concentration_unit.replace("mL", "ml").replace("L", "l")
    label = next((s.label for s in study.sets if s.name == set_name), set_name)
    how = (f"Data room: the mean of the {label.lower()} ({n} subjects in this arm); below the LLOQ counted 0 in the "
           "arithmetic mean and left out of the geometric mean")
    given = {"iv_infusion": f"an IV infusion over {infusion_min:g} min" if infusion_min else "",
             "iv_bolus": "an IV bolus"}.get(route) or (
        f"an oral {formulation.replace('ir_', '')}" + (" (PK-Sim's dissolved formulation: no release input)"
                                                      if formulation in ("solution", "suspension") else ""))
    if dose.unit and dose.unit != "mg":
        given += f"; the dose {dose.value:g} {dose.unit} is {dose_mg:g} mg" + ("/kg" if per_kg else "")
    if comedication:
        given += f", with {comedication} (a DDI arm: never fitted)"
    note = "; ".join([how, f"given as {given}" + (f" ({words})" if words else ""), *about,
                      *([f"read from {read}"] if read else []), *said])
    dataset = ObservedDataset(
        id="ds-dr", kind="profile", study=record, analyte=analyte, matrix=matrix, time_unit="h", unit=unit, series=series,
        origin=Origin.CLIENT, extraction="TABLE", source=source, provider="CLIENT", purpose="model_building",
        proposed_by=by, demographics_choice="entered" if demographics else None, note=note,
        proposed=_proposals(view, sid, demographics=demographics, meals=meals))
    try:
        checked = check_dataset(dataset)
    except ValueError as exc:
        return None, f"{owner}: {exc}"
    notes.extend(said)
    return checked.model_copy(update={"id": _dataset_id(checked)}), ""


HELD = "withheld until the MAP is signed (D-15)"     # `dataroom.withheld.LINE`: what the send says of a blinded study
ONLY_WITHHELD = "available only in a withheld file"  # a value no file the person can see gives (owner, 2026-12-09; T61)
USE_VISIBLE = "use a value from a file you can see, or Reveal for this check"
BLINDED_SINCE = "blinded after it was sent"          # why a dataset an earlier send wrote is no longer accepted (T61)
WITHHELD_SINCE = "its file was withheld after it was sent"   # why an evidence item an earlier send wrote is no longer
CHOSEN_SINCE = "its file was withheld after it was chosen in the slot review"   # why a slot choice is no longer (T62)
DECIDED_WITHHELD = "decided on evidence only in a withheld file"   # a row that follows such a room decision (T63)
USE_VISIBLE_EVIDENCE = "give the decision evidence from a file you can see, or Reveal for this check"
# a number as written ("0.20", "250mg", "−1.43"); never a run after an id's separator ("EX-01") nor "1,000"
_NUMBER = re.compile(r"(?<![\w.,\-/\u2212])([-+\u2212]?)(\d+(?:\.\d+)?)(?![.,]?\d)")
# T68: a report whose statistical set and excluded subjects were not read blocks until a person settles who is out;
# T84: so does a client's statistical set stated as a count no set has, and a concentration table that names no study
_BLOCKING_STUDY = ("TIME_UNIT_NOT_STATED", "UNIT_NOT_STATED", "SAMPLE_CONFLICT", "NO_CONCENTRATIONS", "SPECIAL_POPULATION",
                   "GENOTYPE_GROUPS", "ANALYSIS_SET_NOT_READ", "STATISTICAL_SET_DIFFERS", "STUDY_NOT_NAMED")


def _study_of(owner: str) -> str:
    """The study of an inputs row's owner ("EX-01 · A" is EX-01's arm A)."""
    return owner.split(" · ", 1)[0]


def _gone(unseen: list[InputRow], rows: list[InputRow], sid: str, treatment: str, name: str) -> bool:
    """Whether an arm's row `name` (its own, else its study's) was read only from a withheld file (T62), or follows a
    decision whose evidence only a withheld file gives (T63): one was left out, and no file the person can see gives one."""
    owners = (sid, f"{sid} · {treatment}")
    return (any(r.name == name and r.owner in owners for r in unseen)
            and not any(r.name == name and r.owner in owners for r in rows))


def _withheld_words(decided: bool) -> str:
    """What the send says of a value it leaves out under D-15 (never the value): read only from a withheld file (T61,
    T62), or following a room decision whose evidence only a withheld file gives (T63)."""
    return (f"{DECIDED_WITHHELD} ({HELD}): not sent; {USE_VISIBLE_EVIDENCE}" if decided
            else f"{ONLY_WITHHELD} ({HELD}): not sent; {USE_VISIBLE}")


def _states(chips: tuple[Chip, ...], value: float) -> bool:
    """Whether a chip's own words write the number ("0.20" is 0.2; "250mg" is 250; a number written with a thousands
    separator, "1,000", is not read, so a row whose value only such words give is not sent: the safe failure)."""
    for c in chips:
        if any(_number(m) == value for m in _NUMBER.finditer(c.text)):
            return True
    return False


def _number(m: re.Match[str]) -> float:
    """The number a `_NUMBER` match writes, its sign read ("−1.43" is -1.43)."""
    return float(m.group(2)) * (-1 if m.group(1) in ("-", "\u2212") else 1)


def _seen_row(row: InputRow, seen: tuple[Chip, ...]) -> InputRow | None:
    """A row read from a withheld file and a file the person can see (D-15, T63), as the visible files alone give it: its
    chips into withheld files left out, and its value the visible files' own. None when the row does not hold the visible
    files' value apart from the withheld one's (it is then treated as read only from the withheld file: not sent, said
    without its value).

    - Sides read apart (a conflict's `choices`): the sides a visible file states; one value among them is sent, the
      conflict settled by the withheld side's leaving; two or more stay a conflict, among the visible sides only.
    - Sources the room merged as agreeing: a text value (fed, fasted, a sex, a route) is one statement, the same in each
      file; a number is sent only where a visible chip's words write that number (agreeing within the tolerance is not the
      same number: the row's could be the withheld file's); words with numbers (meal times) are sent only when a visible
      chip writes each number. A calculated number (water per kg, a base dose from a salt) is worked from all its sources,
      and a conflict with no sides is one of them: neither is told apart."""
    keep = {c for c in seen}
    if row.choices:
        sides = [s.model_copy(update={"sources": tuple(c for c in s.sources if c in keep)}) for s in row.choices]
        sides = [s for s in sides if s.sources]
        if not sides:
            return None
        if len({(s.value, s.unit) for s in sides}) == 1:
            side = sides[0]
            files = {c.sha256 or c.file for s in sides for c in s.sources}
            return row.model_copy(update={"value": side.value, "unit": side.unit or row.unit, "sources": seen, "choices": (),
                                          "status": ("verified" if len(files) > 1 else "sponsor") if row.status == "conflict"
                                          else row.status})
        return row.model_copy(update={"sources": seen, "choices": tuple(sides)})
    if row.status == "conflict":
        return None
    if isinstance(row.value, str):
        numbers = [_number(m) for m in _NUMBER.finditer(row.value)]
        # words with no number (fed, fasted, MALE, a route) are one statement; words with numbers (meal times "-0.5; 4")
        # are sent only when a visible chip writes each of them
        if not numbers or (row.status != "calculated" and all(_states(seen, x) for x in numbers)):
            return row.model_copy(update={"sources": seen})
        return None
    if row.status != "calculated" and isinstance(row.value, float | int) and _states(seen, float(row.value)):
        return row.model_copy(update={"sources": seen})
    return None


def _already_loaded(ws: Workspace, study: RoomStudy, found: list[ObservedDataset]) -> str:
    """Why the study's arms are already in the project ("" when they are not): a dataset that Delivery landed or that
    Inputs holds from the same concentration file (not rejected), or a signed Delivery confirmation that covers them
    (the rule of the legacy readers' guard, `intake_review.delivery_covers`). Nothing is loaded twice."""
    from modeler_project import dataset_register
    from modeler_project.intake_landing import is_delivery_dataset
    from modeler_project.intake_review import delivery_covers

    files = {c.sha256: c.file for c in study.sources if c.sha256}
    for d in dataset_register.datasets(ws):
        if from_data_room(d.id) or d.state is EvidenceState.REJECTED or d.source.doc_sha256 not in files:
            continue
        how = "landed by a Delivery confirmation" if is_delivery_dataset(d) else "read on Inputs"
        return (f"{study.study_id}: its concentrations ({files[d.source.doc_sha256]}) are already in the project as dataset "
                f"{d.id} (study {d.study.get('study_id')}, {how}): nothing is loaded twice. Use that one, or reject it "
                "there with the reason before sending it from here")
    covered = delivery_covers(ws, found)
    if covered is not None:
        one, confirmation = covered
        return (f"{study.study_id}: the signed Delivery confirmation {confirmation.id} already covers its concentrations "
                f"({one.source.title}): nothing is loaded twice. It is in the project already; to change it, correct it "
                "on Delivery and confirm there again")
    return ""


def _start_waiting(ws: Workspace) -> list[str]:
    """What Start still needs (the owner's D4, 2026-11-27; plan 2026-11-27-one-way-in step 5): Start's lock is on sending
    to the model, not on looking at or confirming data, so the send waits for it. A project with no brief has no Start
    to finish."""
    from modeler_project.artifacts import ArtifactKind
    from modeler_project.brief import ProjectBrief
    from modeler_project.brief_ops import BRIEF_ID
    from modeler_project.steps import start_problems

    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    return start_problems(ProjectBrief.from_content(version.content)) if version is not None else []


def _brief_apart(ws: Workspace, view: DataRoomView, held: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """The P6 brief items still open (J-02): a room decision not in the brief yet, or a field where Start and the room
    differ. Read only. A project with no brief has none. A decision about a study D-15 withholds (`held`) is not named."""
    from modeler_project.artifacts import ArtifactKind
    from modeler_project.brief import ProjectBrief
    from modeler_project.brief_ops import BRIEF_ID
    from modeler_project.room_decisions import need_items, pending
    from modeler_project.steps import _named

    version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    if version is None:
        return []
    brief = ProjectBrief.from_content(version.content)
    titles = {d.id: (f"a decision about a study {HELD}" if d.id in held else d.title) for d in view.decisions}
    apart: list[str] = []
    for item in need_items(pending(brief, view), brief, view):
        if item.kind == "not_in_brief":
            apart.append(f"{titles.get(item.decision, item.decision)}: not in the brief yet (Apply it in Needs you)")
        elif item.kind == "two_values":
            said = {v.side: v.value for v in item.values}
            apart.append(f"{_named(item.path)}: Start says {said.get('start', '')}, the room {said.get('room', '')} "
                         "(settle it in Needs you)")
    return apart


def plan_publication(view: DataRoomView, *, by: str, ws: Workspace | None = None, study_guard: bool = True,
                     hidden: BlindedSources | None = None) -> Publication:
    """What would be sent and what blocks it; nothing is written. With the project's workspace (`ws`), a study already
    in the project through Delivery or Inputs blocks too. `hidden`: what D-15 withholds now (the one rule,
    `BlindedSources`; T52): a withheld study's arms are not sent, said in a note that names nothing of it, and its open
    decisions still block, counted, not named; its id is matched by the blinding key (`dataroom.withheld`). A value read
    from a withheld file is not sent, whatever it is (the owner, 2026-12-09; T61): a compound value or a release that only
    such a file gives is said "available only in a withheld file", without its value; one a visible file gives too is sent
    from that file. A dataset an earlier send wrote for a study blinded since is said (`publish` supersedes it)."""
    from modeler_project.dataroom.withheld import RoomWithheld, _Filter, held_decisions, held_scope, held_studies, withheld_of

    withheld = withheld_of(view, hidden) if hidden else RoomWithheld({}, {})
    held = held_studies(view, withheld)
    scope = held_scope(withheld, held)
    held_ids = held_decisions(view, scope)
    into = _Filter(view, withheld)

    def seen(chips: tuple[Chip, ...]) -> tuple[Chip, ...]:
        """The chips into files the person can see (all of them while nothing is withheld)."""
        return tuple(c for c in chips if not into.chip(c.model_dump(mode="python"))) if withheld else chips

    unseen: set[str] = set()          # compound inputs only a withheld file gives (by CPF id)
    blocked: list[str] = []
    notes: list[str] = []
    # the population, sex and meal template are chosen on Inputs (D1): their suggestions go there as proposals
    open_ = [d for d in view.decisions if not d.chosen and not d.on_inputs]
    waiting = [d.title for d in open_ if d.id not in held_ids]
    if unnamed := sum(d.id in held_ids for d in open_):
        waiting.append(f"{unnamed} open decision{'s' if unnamed > 1 else ''} about a study {HELD}")
    if waiting:
        blocked.append("decisions waiting: " + "; ".join(waiting))
    if not view.question_confirmed:
        blocked.append("the question card is not confirmed")
    if ws is not None and (start := _start_waiting(ws)):
        blocked.append("Start is not finished: " + "; ".join(start))
    if ws is not None and (apart := _brief_apart(ws, view, held_ids)):
        blocked.append("the brief and the room's decisions differ: " + "; ".join(apart))
    rows = list(view.inputs)
    # D-15 (T63): a row read from a withheld file and a file the person can see is sent from the visible file alone, with
    # that file's value (`_seen_row`); a row that does not hold the visible file's value apart is left with its withheld
    # chips only, so it goes as a row read only from a withheld file (below: not sent, said without its value). A
    # formulation's rows follow their dissolution profile (T61); a person's entry is theirs
    stripped: set[int] = set()        # rows left with their withheld chips only (T63): sent as read only from them
    if withheld:
        for n, r in enumerate(rows):
            if (r.block in ("formulation", "observed") or r.status in ("entered", "missing") or r.value is None
                    or not (visible := seen(r.sources)) or len(visible) == len(r.sources)):
                continue
            shown = _seen_row(r, visible)
            if shown is None:
                shown = r.model_copy(update={"sources": tuple(c for c in r.sources if c not in visible), "choices": ()})
                stripped.add(id(shown))
            rows[n] = shown
    # D-15 (T63): a room decision whose evidence only a withheld file gives (none of its chips is in a file the person can
    # see): the rows that follow it are not sent, chosen or not; the person gives the decision visible evidence, or reveals
    decided = {d.id for d in view.decisions if withheld and d.evidence and not seen(d.evidence)}

    def by_decision(r: InputRow) -> bool:
        """Whether the row follows such a decision and nothing on it is read from a file the person can see (T63): a
        visible source of its own value stands for it (T61). A proposal no one chose yet (a missing row) waits for its
        choice as before."""
        return r.decision in decided and r.status != "missing" and not seen(r.sources)

    # D-15 (T62): a visible study's own row (fed or fasted, water, meals, dose, demographics) read only from a withheld file
    # is not sent: the row is left out, as if no file said it, and said without its value; a visible source of the same
    # thing (the study's statement beside an arm's own words) is used instead. A held study's rows are not sent at all
    visible_studies = {s.study_id for s in view.studies if s.study_id not in held}
    # a person's choice (entered, or a room decision chosen) is theirs, unless the decision rests on a withheld file only
    # (T63); a row no file gives a value of is missing, not withheld
    unseen_rows = [r for r in rows if withheld and _study_of(r.owner) in visible_studies and r.block != "observed" and (
        by_decision(r) or id(r) in stripped or (r.status not in ("entered", "missing") and r.value is not None
                                                and not r.decision and r.sources and not seen(r.sources)))]
    if unseen_rows:
        dropped = {id(r) for r in unseen_rows}
        rows = [r for r in rows if id(r) not in dropped]
        notes += [f"{r.owner}: {r.label}: {_withheld_words(by_decision(r))}" for r in unseen_rows]

    def gone(sid: str, treatment: str, name: str) -> str:
        """What the send says of an arm's row it left out under D-15 (`_gone`), "" when it did not."""
        if not _gone(unseen_rows, rows, sid, treatment, name):
            return ""
        owners = (sid, f"{sid} · {treatment}")
        return _withheld_words(any(by_decision(r) for r in unseen_rows if r.name == name and r.owner in owners))

    literature = literature_files(view)
    decisions = {d.id: d for d in view.decisions}
    chosen = {d.id: d.chosen or d.suggested for d in view.decisions}
    # the values a person chose in the slot review (T17): each stands for its CPF id, and the room's is not sent beside it
    slot = _slot_items(ws, withheld) if ws is not None else {}
    convention = decisions.get(MEDIA_CONVENTION)
    ref_solubility = None
    if chosen.get("solubility-ref") and view.solubility:
        try:
            ref_solubility = view.solubility[int(chosen["solubility-ref"].split("-")[1])]
        except (IndexError, ValueError):
            ref_solubility = None
    evidence: list[EvidenceItem] = []
    for row in rows:
        if row.block != "compound":
            continue
        if by_decision(row) and row.value is not None and (row.status == "entered" or not row.sources):
            # D-15 (T63): its decision rests on a withheld file only; neither its value nor the evidence is said
            unseen.add(row.name)
            notes.append(f"{row.label}: {_withheld_words(True)}")
        elif row.status == "conflict" and row.name == "phys.solubility.ref_ph":
            blocked.append(f"{row.label}: {row.note}")
        elif row.status == "conflict":
            blocked.append(f"{row.label}: the sources disagree; choose one (enter it) before sending")
        elif row.value is not None and row.status != "missing":
            if row.status != "entered" and row.sources and not seen(row.sources):
                # D-15 (T61): no file the person can see gives it; neither its value nor its quote is said
                unseen.add(row.name)
                notes.append(f"{row.label}: {ONLY_WITHHELD} ({HELD}): not sent; {USE_VISIBLE}")
                continue
            if not isinstance(row.value, float):
                blocked.append(f"{row.label}: {row.value!r} is not one number")
                continue
            by_convention = (row.name == "phys.solubility.ref_ph" and row.status != "entered" and ref_solubility is not None
                             and ref_solubility.ph_by_convention)
            derivation = f"; {row.note}" if row.decision == elimination.DECISION and row.note else ""   # how (T1b)
            if row.origin == "lower bound":       # a bound used as the value goes with its words (T26)
                derivation = f"; {row.note}"
            evidence.append(_evidence(row, row.name, row.value, by=by, note=f"Data room: {row.label}{derivation}", literature=literature,
                                      chips=seen(row.sources), flags=("lower_bound",) if row.origin == "lower bound" else (),
                                      convention=convention_words(ref_solubility.medium, row.value, convention)
                                      if by_convention and ref_solubility is not None else ""))
    pair = {"phys.solubility.ref", "phys.solubility.ref_ph"}
    if unseen & pair:
        # the reference solubility and its pH go together (T61): one of them only a withheld file gives, so neither goes
        evidence = [e for e in evidence if e.target not in pair]
        unseen |= pair
    names = {r.name for r in rows if r.block == "compound" and r.value is not None} - unseen
    ref, ref_ph = "phys.solubility.ref", "phys.solubility.ref_ph"
    picked = {k: slot[k] for k in (ref, ref_ph) if k in slot}     # the pair's members chosen in the slot review (T17)
    if ref in names | picked.keys() and ref_ph not in names | picked.keys():
        if ref in picked and ref not in names:
            # T92: where the person does it before the send, in the room (the slot map's row, the Reference pH row)
            blocked.append(f"the reference solubility has no pH: {_picked_words(picked[ref])} has none; choose its pH "
                           "in the slot review (What PK-Sim needs, Every input, by building block), or enter the pH it was "
                           "measured at on the Reference pH row (Send to PK-Sim, Values to enter or settle before the send)")
        else:
            blocked.append("the reference solubility has no pH: choose a solubility with its pH, or enter the pH")
    elif ref_solubility is not None and ref not in names | unseen | picked.keys():
        # a chosen solubility with no value (a bound left, words that are no number) is never sent as missing (T26)
        blocked.append(f"the reference solubility has no value ({ref_solubility.as_written!r} in "
                       f"{ref_solubility.medium or 'its medium'}): use a bound as the value, choose another solubility, "
                       "or enter one")
    # the reference solubility and its pH are one pair from one writer (T71; T66 R-21): the slot review's member goes with
    # the room's other member only when the room gives that member too, the same value from the same file (its own pair;
    # a value that differs is asked below), or the room has none and the person entered the other one for it. Otherwise
    # the two would be two measurements' halves
    own = {r.name: r for r in rows if r.block == "compound"}
    sent = {e.target: e for e in evidence}

    def same_pair(m: str) -> bool:
        """The slot review's member is the room's own: the same value, read from the same file (a value that only
        coincides, from another medium, is not)."""
        room, mine = sent.get(m), picked[m]
        return (room is not None and _same_value(m, mine, room)
                and (not mine.source.doc_sha256 or mine.source.doc_sha256 == room.source.doc_sha256))

    for mine, other in ((ref, ref_ph), (ref_ph, ref)):
        differs = mine in sent and not _same_value(mine, picked[mine], sent[mine]) if mine in picked else False
        # a value that differs from the room's is asked below (two values chosen); here, the halves of two measurements
        # a member the person entered goes with the slot review's when the room has no value of its own beside it
        if (mine in picked and other in names - picked.keys() and not differs and not same_pair(mine)
                and not (own[other].status == "entered" and mine not in names)):
            room = own[other]
            what = {ref: "solubility", ref_ph: "pH"}
            blocked.append(
                f"the reference solubility and its pH are not one pair: the {what[mine]}, {_picked_words(picked[mine])}, "
                f"and the {what[other]}, {_shown(room.value, room.unit)} in the room ({room.label}). Send both from one "
                f"source: reject the slot review's choice on its row of the slot map (What PK-Sim needs, Every input, by "
                f"building block) or on Inputs (the room's pair is sent), or give the room the same {what[mine]}, from the "
                f"same file")
    formulations: dict[str, str] = {}
    unseen_release: set[str] = set()   # products whose release only a withheld file gives (T61)
    fits: dict[str, tuple[dict[str, str], tuple[str, ...], str, tuple[Chip, ...]]] = {}
    rules = load_rules()
    for row in rows:
        if row.block != "formulation":
            continue
        name = slug(row.owner)
        if row.name == "Formulation_Tablet_Weibull":
            if chosen.get(f"release-model:{row.owner}") == "particles":
                blocked.append(f"{row.owner}: particle dissolution needs the particle size and solubility entered as "
                               "inputs; send it with the Weibull release, or enter them")
                continue
            fitted = [r for r in rows if r.block == "formulation" and r.owner == row.owner and r.name in (
                "Dissolution time (50% dissolved)", "Dissolution shape") and isinstance(r.value, float)]
            if len(fitted) < 2:
                blocked.append(f"{row.owner}: its Weibull fit did not give t50 and shape (too few time points)")
                continue
            profile = next((d for d in view.dissolution if d.id == chosen.get(f"release:{row.owner}")), None)
            if profile is None:
                blocked.append(f"{row.owner}: the chosen dissolution profile is not in the room")
                continue
            if profile.sources and not seen(profile.sources):
                unseen_release.add(row.owner)     # D-15 (T61): its arms say so, below
                continue
            visible = seen(profile.sources)[:1]   # a profile a visible file gives too is sent from that file
            conditions, flags = _fit_record(profile, convention)
            remark = release_remark(profile, rules)
            if remark:
                notes.append(f"{row.owner}: {remark}")
            fits[row.owner] = (conditions, flags, remark, visible)
            formulations[row.owner] = name
            kind = _evidence(row.model_copy(update={"status": "calculated"}), f"form.{name}.type", "Weibull", by=by,
                             note=f"Data room: {row.owner}" + (f"; {remark}" if remark else ""), literature=literature,
                             chips=visible, conditions=conditions)
            # the release model is chosen on Inputs (the owner's D1): the Weibull fit is sent, as the room suggests, with
            # the room's reason as a proposal to confirm or change there (plan 2026-11-26 §8)
            if proposal := _release_proposal(decisions.get(f"release-model:{row.owner}")):
                kind = kind.model_copy(update={"proposed": proposal})
            evidence.append(kind)
            continue
        key = {"Dissolution time (50% dissolved)": "t50", "Dissolution shape": "shape", "Lag time": "lag"}.get(row.name)
        if key and isinstance(row.value, float) and row.owner in formulations:
            conditions, flags, remark, chips = fits[row.owner]
            evidence.append(_evidence(row, f"form.{name}.weibull.{key}", row.value, by=by, literature=literature,
                                      note=f"Data room: {row.note}" + (f"; {remark}" if remark and remark not in row.note else ""),
                                      chips=seen(row.sources) or chips, conditions=conditions, flags=flags))
    from modeler_project.evidence import assess

    for item in evidence:
        flags = assess(item).flags
        if item.unit and any(f.startswith("needs_conversion") for f in flags):
            blocked.append(f"{item.target}: {item.value} {item.unit} cannot be converted to PK-Sim's unit; enter it in "
                           "PK-Sim's unit")
    datasets: list[ObservedDataset] = []
    for study in view.studies:
        sid = study.study_id
        if sid in held:          # D-15 (T52): nothing blinded is written as an accepted dataset; its problems block nothing
            continue
        bad = [p.message for p in study.problems if p.code in _BLOCKING_STUDY]
        if bad:
            blocked.append(f"{sid}: " + "; ".join(bad))
            continue
        if why := multiple_dose_block(study):
            blocked.append(f"{sid}: {why}")
            continue
        set_name = chosen.get(f"analysis-set:{sid}", "modeling")
        arm_codes = {a.treatment for a in study.arms}
        treatments = {p.treatment for p in study.profiles}
        if treatments - arm_codes:
            blocked.append(f"{sid}: what treatment {', '.join(sorted(treatments - arm_codes))} stands for is not "
                           "given (its product is unknown)")
        sent = [a for a in study.arms if a.treatment in treatments]
        # each arm's route from its own words (an IV and an oral arm in one crossover), else the study's
        how = {a.treatment: arm_administration(a, facts=study.facts, products=view.products, analyte=study.analyte)
               for a in sent}
        given: dict[str, tuple[str, float | None, str]] = {}      # treatment -> (route, infusion minutes, a note)
        for arm in sent:
            adm = how[arm.treatment]
            if adm.route == "" and adm.why == NO_ROUTE:
                unstated = (f"{sid}: the route is not stated in the files: sent as oral, the route of the tablets whose "
                            "dissolution gives each arm's release; say so if it is not")
                given[arm.treatment] = ("oral", None, unstated)
            elif adm.route in ("", "other"):
                blocked.append(f"{sid} arm {arm.treatment}: {adm.why}")
            elif adm.route == "oral":
                given[arm.treatment] = ("oral", None, "")
            else:
                # an infusion time no word states: the dosing data's (calculated) or a person's (entered), as the room shows it
                entered = next((r for r in rows if r.owner == f"{sid} · {arm.treatment}"
                                and r.name == infusion_key(sid, arm.treatment) and r.status in ("entered", "calculated")), None)
                if entered is None and (why := gone(sid, arm.treatment, infusion_key(sid, arm.treatment))):
                    blocked.append(f"{sid} arm {arm.treatment}: its {INFUSION_LABEL.lower()} is {why}")
                    continue
                route, minutes, why = arm_infusion(adm, entered.value if entered else None)
                if not route:
                    blocked.append(f"{sid} arm {arm.treatment}: {why} (enter it on the arm's {INFUSION_LABEL} in the "
                                   "Data room's inputs)")
                else:
                    given[arm.treatment] = (route, minutes, "")
        oral = [a for a in sent if given.get(a.treatment, ("",))[0] == "oral"]
        food_rows = {r.owner: r for r in rows if r.name == "Food state" and (r.owner == sid or r.owner.startswith(f"{sid} · "))}
        food = {a.treatment: (food_rows.get(f"{sid} · {a.treatment}") or food_rows.get(sid)) for a in oral}
        # an arm whose fed or fasted only a withheld file says (T62): blocked below, its meals not placed by a guess
        unsaid = {a.treatment: why for a in oral if food[a.treatment] is None and (why := gone(sid, a.treatment, "Food state"))}
        placed: dict[str, list[dict[str, Any]]] = {}
        if oral:
            # food and meals are an oral dose's: an IV arm has neither on its record
            if why := next((w for r in unseen_rows if r.owner == sid and r.block == "event" and (w := gone(sid, "", r.name))),
                           ""):
                blocked.append(f"{sid}: its meal times are {why}")
                continue
            meals, meal_problem = _meals(rows, sid)
            if meal_problem:
                blocked.append(meal_problem)
                continue
            dosed = [a for a in oral if a.treatment not in unsaid]
            states = {a.treatment: str(food[a.treatment].value) if food[a.treatment] is not None else None  # type: ignore[union-attr]
                      for a in dosed}
            fed = [a for a in dosed if states[a.treatment] == "fed"]
            kinds = {a.treatment: k for a in fed if (k := _meal_kind(a.meaning))}
            if any(m["time_h"] <= 0 for m in meals) and len(set(kinds.values())) > 1:
                blocked.append(f"{sid}: its fed arms name different meals (" + "; ".join(f"{t}: {k}" for t, k in sorted(kinds.items()))
                               + "), and the study's one meal decision would give every fed arm the same: decide which meal "
                               "each fed arm had (a meal per arm is not sent yet)")
                continue
            placed, said, unplaced = _place_meals(sid, dosed, states, meals)
            if unplaced:
                blocked += unplaced
                continue
            notes += said
        found: list[ObservedDataset] = []
        for arm in sent:
            if arm.treatment not in given:
                continue
            route, minutes, route_note = given[arm.treatment]
            # what the arm's record cannot go without (its dose, the individual's population and sex): only a withheld
            # file gives it, said so rather than "not known"
            if unsaid_arm := {r.label: why for r in unseen_rows if r.name in ("InputDose", "Population", "Gender")
                              and r.owner in (sid, f"{sid} · {arm.treatment}") and (why := gone(sid, arm.treatment, r.name))}:
                blocked.append(f"{sid} arm {arm.treatment}: " + "; ".join(f"{label}: {why}" for label, why in unsaid_arm.items()))
                continue
            # what else the arm was given (a perpetrator): on its record, the split classes it DDI, never fitted
            with_drug, unclear = comedication(arm, facts=study.facts, analyte=study.analyte, arms=sent)
            if unclear:
                blocked.append(f"{sid} arm {arm.treatment}: {unclear}")
                continue
            if route != "oral":
                got, why = _dataset(study, arm, set_name, view=view, rows=rows, by=by, route=route, infusion_min=minutes,
                                    words=how[arm.treatment].words, comedication=with_drug, notes=notes)
                found.append(got) if got is not None else blocked.append(why)
                continue
            if not arm.product:
                blocked.append(f"{sid} arm {arm.treatment}: its product is not known ({arm.meaning or 'no meaning given'})")
                continue
            if modified := _modified_release(view, arm):
                blocked.append(f"{sid} arm {arm.treatment}: {arm.product} is a modified-release product ({modified!r}): "
                               "modified release is not sent yet (the room fits an immediate-release tablet's Weibull "
                               "release, and the MS-01 split classes modified-release studies apart, PO-MR)")
                continue
            liquid = how[arm.treatment].form if how[arm.treatment].form in ("solution", "suspension") else ""
            if arm.product in unseen_release and not liquid:
                blocked.append(f"{sid} arm {arm.treatment}: {arm.product}'s release is {_withheld_words(False)}")
                continue
            if arm.product not in formulations and not liquid:
                blocked.append(f"{sid} arm {arm.treatment}: {arm.product} has no release input (no dissolution "
                               "profile of it was read); its data request asks for one")
                continue
            state = food[arm.treatment]
            if arm.treatment in unsaid:
                blocked.append(f"{sid} arm {arm.treatment}: fed or fasted is {unsaid[arm.treatment]}")
                continue
            if state is None or state.value not in ("fed", "fasted"):
                blocked.append(f"{sid} arm {arm.treatment}: the study does not say fed or fasted")
                continue
            if arm.product in formulations:
                kind = "ir_capsule" if any(_CAPSULE.search(w) for w in _product_words(view, arm)[1]) else "ir_tablet"
                name: str | None = formulations[arm.product]
            else:
                # an oral solution or suspension: PK-Sim's Dissolved formulation, no release to fit (campaign.round_build)
                kind, name = liquid, None
            got, why = _dataset(study, arm, set_name, view=view, rows=rows, by=by, route="oral", formulation_name=name,
                                formulation=kind, route_note=route_note, food=str(state.value),
                                meals=placed[arm.treatment], words=how[arm.treatment].words, comedication=with_drug,
                                notes=notes)
            if got is None:
                blocked.append(why)
            else:
                found.append(got)
        if ws is not None and found and (why := _already_loaded(ws, study, found)):
            blocked.append(why)
            continue
        datasets += found
    if count := sum(s.study_id in held for s in view.studies):
        notes.append(f"{count} stud{'ies' if count > 1 else 'y'} {HELD}: {'their' if count > 1 else 'its'} arms' profiles "
                     "are not sent")
    for product in sorted(unseen_release - {a.product for s in view.studies if s.study_id not in held for a in s.arms}):
        notes.append(f"{product}: its release is {_withheld_words(False)}")
    if ws is not None and hidden and (since := blinded_since(ws, withheld, hidden)):
        notes.append(f"{len(since)} dataset{'s' if len(since) > 1 else ''} an earlier send wrote, of a study {HELD} since: "
                     f"no longer accepted at this send ({BLINDED_SINCE})")
    if ws is not None and hidden and (read := withheld_since(ws, withheld)):
        notes.append(f"{len(read)} value{'s' if len(read) > 1 else ''} an earlier send wrote from a file {HELD} since: "
                     f"no longer accepted at this send ({WITHHELD_SINCE})")
    if ws is not None and withheld and (since := chosen_since(ws, withheld)):
        notes.append(f"{len(since)} value{'s' if len(since) > 1 else ''} chosen in the slot review from a file {HELD} "
                     f"since: not used, and no longer accepted at this send ({CHOSEN_SINCE}); choose again from a file you "
                     "can see")
    if slot:
        # a value a person chose in the slot review (T17) stands: the send does not add a second one beside it. One the
        # room holds as a person's too (a room decision, an entry) that differs is never left behind silently (T71; T66
        # R-21): the send waits until the person keeps one. One the room only read from a file is said, both values
        read = {r.name for r in rows if r.block == "compound" and r.status != "entered" and not r.decision}
        for e in evidence:
            mine = slot.get(parameters.canonical(e.target))
            if mine is None:
                continue
            who = mine.decided_by or "a person"
            if _same_value(parameters.canonical(e.target), mine, e):
                notes.append(f"{e.target}: not sent, the value chosen in the slot review by {who} stands")
            elif e.target in read:
                notes.append(f"{e.target}: the room's {_shown(e.value, e.unit)} not sent; the value chosen in the slot "
                             f"review by {who}, {_shown(mine.value, mine.unit)}, stands")
            else:
                row = own.get(e.target)
                how = "entered" if row is not None and row.status == "entered" else "chosen in Decisions"
                label = f"{row.label} ({e.target})" if row is not None else e.target
                blocked.append(f"{label}: two values are chosen and one is sent: {_picked_words(mine)} and "
                               f"{_shown(e.value, e.unit)} in the room ({how}). Keep the room's: reject the slot review's "
                               "choice on its row of the slot map (What PK-Sim needs, Every input, by building block) or on "
                               "Inputs; keep the slot review's: give the room the same value")
        evidence = [e for e in evidence if parameters.canonical(e.target) not in slot]
    from modeler_project.evidence_register import refused_literature

    # a literature value of the client's own product's id is refused at write time (T43): said here, never sent
    refused = [e for e in evidence if refused_literature(e)]
    notes += [f"{e.target}: not sent, a literature value ({refused_literature(e)})" for e in refused]
    evidence = [e for e in evidence if e not in refused]
    # the owner's invariant (2026-12-09, T54): no value without the unit its parameter needs reaches the send, whatever
    # wrote it (a pick, an entered value, a decision, a file or a paper). The unit a parameter needs is the harvested
    # storage unit (MS-01 §2.2 via `parameters.storage_family`); a dimensionless parameter or a fraction needs none.
    # Checked on what is sent, after the slot review's choices and the refused literature are left out
    labels = {r.name: r.label for r in rows}
    for item in evidence:
        family = parameters.storage_family(item.target)
        if (isinstance(item.value, int | float) and not item.unit and isinstance(family, str) and family != "fraction"):
            label = labels.get(item.target, "")
            blocked.append(f"{item.target}{f' ({label})' if label else ''}: {item.value} has no unit; PK-Sim needs it in "
                           f"{family}. Enter it with its unit on its row (Enter) before sending")
    if ws is not None and study_guard and datasets:
        from modeler_project.dataroom.slot_review import study_differences
        from modeler_project.dataroom.store import DataRoomStore

        # a value a person accepted in the slot review that the study record does not hold blocks until settled (T43)
        blocked += study_differences(DataRoomStore(ws), [d.study for d in datasets], withheld=withheld)
    return Publication(evidence=tuple(evidence), datasets=tuple(datasets), blocked=tuple(dict.fromkeys(blocked)),
                       notes=tuple(dict.fromkeys(notes)))


# --- what the send rested on --------------------------------------------------------------------------------------------


def sent_readings(store: DataRoomStore) -> dict[str, str]:
    """The frozen readings a send rests on (spec 2026-12-10 §5.1, plan T79): for every file of the room whose extraction
    the project holds, the reading the project accepted for its content (`ReadingStore.used`), sha256 → reading id. A
    file whose extraction rests on no reading is listed too, never left out: "extraction:<its agent>" (a CDISC dataset
    code described, "extraction:code"; an extraction from before frozen readings that no run has kept as an imported
    reading yet, "extraction:A8")."""
    from modeler_project.dataroom.file_readings import ReadingStore

    readings, project = ReadingStore(store.ws), store.ws.project_id
    out: dict[str, str] = {}
    for f in store.files():
        if f.duplicate_of or f.same_content_as or (got := store.extraction(f.sha256)) is None:
            continue
        used = readings.used(f.sha256, project)
        out[f.sha256] = used.reading_id if used is not None else f"extraction:{got[1].get('agent') or 'unknown'}"
    return dict(sorted(out.items()))


def publication_basis(view: DataRoomView, plan: Publication, *, hidden: BlindedSources | None, readings: dict[str, str],
                      question: dict[str, Any] | None = None) -> dict[str, Any]:
    """What a send rests on, for the plan and the MAP to read (the shape is in the module docstring). `question`: the
    store's record of the question card (who confirmed it, when). `room_basis` is the reading of the room the brief,
    the plan, the MAP and the VBE panel take (`modeler_project.room_basis`), as it stood when sent: after a send they
    read it from here, so a decision changed in the room later reaches them only with the next send.

    `readings` (required: `sent_readings`): the frozen reading behind each extraction the send rests on, so the record
    names the readings with the project's choices (spec §5.1, plan T79).

    `hidden` (required: the basis is never written without the rule): what D-15 withholds now. A study it withholds (as
    the send holds it, `withheld.held_studies`) is recorded as existing, nothing more (T61): `blinded_studies` counts
    them; their NCA (not reproduced, its reproduction), BLQ and BE lines and their decisions are left out, as are the
    open data requests that name one; in `room_basis` their decisions keep what was chosen (the brief's scenarios read
    it) without the reason or why, and their multiple-dose block carries neither id nor reason. Their arms stay in
    `room_basis` (the split's metadata, which D-15 keeps)."""
    # imported here: room_basis reads this module (`slug`)
    from modeler_project.dataroom.withheld import (
        RoomWithheld,
        held_decisions,
        held_scope,
        held_studies,
        strip_cites,
        withheld_of,
    )
    from modeler_project.room_basis import RoomBasis, basis_from_view

    withheld = withheld_of(view, hidden) if hidden else RoomWithheld({}, {})
    held = held_studies(view, withheld)
    scope = held_scope(withheld, held)       # the rule's studies and every study whose values rest on a withheld file
    held_ids = held_decisions(view, scope)
    studies = [s for s in view.studies if s.study_id not in held]
    requests = [r for r in view.requests if r.status == "open"
                and not any(scope.names(t) for t in (r.title, r.why, r.wording, r.input))]
    room = basis_from_view(view, blinded=held)
    if room is not None and withheld:
        keep = {r.id for r in requests}
        sent = {e.target.removeprefix("form.").removesuffix(".type") for e in plan.evidence if e.target.endswith(".type")}
        room = room.model_copy(update={
            "products": tuple(p.model_copy(update={"sent": p.sent and p.formulation in sent}) for p in room.products),
            "decisions": tuple(d.model_copy(update={"reason": "", "why": ""}) if d.id in held_ids else d
                               for d in room.decisions),
            "open_requests": tuple(r for r in room.open_requests if r.id in keep),
            "nca_differ": tuple(x for x in room.nca_differ if not any(x.startswith(f"{s}:") for s in held)),
            "blq": tuple(x for x in room.blq if not any(x.startswith(f"{s}:") for s in held)),
            "be": tuple(b for b in room.be if b.study not in held)})
        # no quote from a withheld file (its file, part and words), at any depth: the card's, the arms', the products'
        room = RoomBasis.model_validate(strip_cites(room.model_dump(mode="python"), view, withheld))
    apps = next((d for d in view.decisions if d.id == checklist.DECISION), None)
    in_force = checklist.chosen_applications(apps)
    chosen = {d.id: d.chosen or d.suggested for d in view.decisions}

    def option(d: RoomDecision) -> str:
        pick = d.chosen or d.suggested
        return next((o.label for o in d.options if o.id == pick), pick)

    confirmed = view.question_confirmed
    return {
        "format": BASIS_FORMAT,
        "rules": view.rules,
        "question": {"card": view.question.model_dump(mode="json") if view.question else None, "confirmed": confirmed,
                     "confirmed_by": str((question or {}).get("by", "")) if confirmed else "",
                     "confirmed_at": str((question or {}).get("at", "")) if confirmed else ""},
        "applications": None if apps is None else {
            "chosen": apps.chosen or apps.suggested, "by_person": apps.chosen is not None, "ids": [a.id for a in in_force],
            "labels": [a.label for a in in_force], "reason": apps.reason, "by": apps.by, "at": apps.at},
        "decisions": [{"id": d.id, "title": d.title, "chosen": d.chosen or d.suggested, "option": option(d),
                       "suggested": d.suggested, "by_person": d.chosen is not None, "reason": d.reason, "by": d.by,
                       "at": d.at} for d in view.decisions if d.id != checklist.DECISION and d.id not in held_ids],
        "open_requests": [{"id": r.id, "area": r.area, "title": r.title, "why": r.why, "wording": r.wording,
                           "checklist": r.checklist, "input": r.input} for r in requests],
        "nca_differ": [{"study_id": s.study_id, "subject": n.subject, "period": n.period, "treatment": n.treatment,
                        "metric": metric, "difference_percent": n.differences.get(metric), "client": n.client.get(metric)}
                       for s in studies for n in s.nca for metric, tier in sorted(n.tiers.items()) if tier == "differ"],
        "nca_reproduction": [{"study_id": s.study_id, **s.nca_reproduction.model_dump(mode="json")}
                             for s in studies if s.nca_reproduction is not None],
        "blq": [{"study_id": s.study_id, "lloq": s.lloq, "unit": s.concentration_unit,
                 "analysis_set": chosen.get(f"analysis-set:{s.study_id}", "modeling"),
                 "arithmetic_mean": "below the LLOQ counted as 0",
                 "geometric_mean": "below the LLOQ left out (quantifiable values only)"} for s in studies],
        "blinded_studies": len(held),
        "notes": list(plan.notes),
        "room_basis": room.model_dump(mode="json") if room is not None else None,
        "readings": dict(sorted(readings.items())),
    }


def basis_sha256(basis: dict[str, Any]) -> str:
    """The sha256 of a basis as stored: canonical JSON (sorted keys, no spaces), UTF-8."""
    return _digest(basis)


def publication_id(at: datetime | None = None) -> str:
    """A new publication's id: its UTC time and 6 random hex digits (two sends of the same content in one second are two
    publications, each signed)."""
    return f"pub-{(at or datetime.now(UTC)):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"


def publication_record(pub_id: str, *, basis: dict[str, Any], plan: Publication, written: dict[str, Any], by: str,
                       reason: str, signature_id: str = "", signed_record: str = "", intent: str = "", by_name: str = "",
                       manifestation: str = "") -> dict[str, Any]:
    """The publication's file (`DataRoomStore.put_publication`); the shape is in the module docstring."""
    return {
        "format": FORMAT, "id": pub_id, "at": datetime.now(UTC).isoformat(timespec="seconds"), "by": by, "reason": reason,
        "signature_id": signature_id,
        "signed_record_sha256": hashlib.sha256(signed_record.encode()).hexdigest() if signed_record else "",
        "intent": intent, "by_name": by_name, "manifestation": manifestation,
        "basis_sha256": basis_sha256(basis), "basis": basis,
        "evidence": [{"id": e.id, "target": e.target, "value": e.value, "unit": e.unit, "source_type": e.source_type.value,
                      "provider": e.provider, "extraction": e.extraction.value, "note": e.note} for e in plan.evidence],
        "datasets": [{"id": d.id, **{k: d.study.get(k) for k in ("study_id", "n", "route", "design", "formulation",
                                                                    "food_state", "meals", "water_ml_per_kg",
                                                                    "demographics")},
                      "demographics_choice": d.demographics_choice, "analyte": d.analyte, "matrix": d.matrix,
                      "note": d.note} for d in plan.datasets],
        "written": {k: written.get(k, 0) for k in ("evidence", "datasets", "skipped", "superseded")},
        "superseded": {"evidence": list(written.get("superseded_evidence", [])),
                       "datasets": list(written.get("superseded_datasets", []))},
    }


# --- sending ---------------------------------------------------------------------------------------------------------------


def blinded_since(ws: Workspace, withheld: RoomWithheld, hidden: BlindedSources) -> list[ObservedDataset]:
    """The accepted datasets an earlier send wrote whose study D-15 withholds now (T61): its id is a withheld study's, or
    names one ("EX-01-A", the arm's record), by the one rule (`BlindedSources.holds`, `RoomWithheld.held`), or its
    concentrations were read from a withheld file."""
    from modeler_project import dataset_register

    if not hidden:
        return []
    return [d for d in dataset_register.datasets(ws)
            if from_data_room(d.id) and d.state is EvidenceState.ACCEPTED
            and (hidden.holds({"id": d.id, "study": d.study}) or withheld.held(d.study.get("study_id"))
                 or withheld.file(d.source.doc_sha256))]


def withheld_since(ws: Workspace, withheld: RoomWithheld) -> list[EvidenceItem]:
    """The accepted evidence items an earlier send wrote from a file D-15 withholds now (T61): the model does not rest on
    a file the person cannot see."""
    from modeler_project import evidence_register

    if not withheld:
        return []
    return [i for i in evidence_register.items(ws) if from_data_room(i.id) and i.state is EvidenceState.ACCEPTED
            and withheld.file(i.source.doc_sha256)]


def chosen_since(ws: Workspace, withheld: RoomWithheld) -> list[EvidenceItem]:
    """The values a person chose in the slot review (T17, `ev-sr`) that still stand and were read from a file D-15
    withholds now (T62): values read from a withheld file are not sent (the owner, 2026-12-09); `publish` rejects them."""
    from modeler_project import evidence_register

    if not withheld:
        return []
    return [i for i in evidence_register.items(ws) if i.id.startswith("ev-sr") and i.state is EvidenceState.ACCEPTED
            and withheld.file(i.source.doc_sha256)]


def publish(ws: Workspace, view: DataRoomView, *, by: str, reason: str, hidden: BlindedSources,
            publication: str = "") -> dict[str, Any]:
    """Write the publication (refused while anything blocks it): each new item proposed and accepted; the same content
    skipped; an earlier Data room item of a target or study sent again rejected, superseded by this publication.
    `hidden` (required: the send never writes without the rule): what D-15 withholds now, whose studies are not written
    (`plan_publication`), and whose datasets an earlier send wrote are no longer accepted: each is rejected, superseded by
    this publication with the reason "blinded after it was sent" (audited by the register; T61), so a send after the MAP
    is signed accepts it again. Returns the counts and the ids superseded (`superseded_evidence`, `superseded_datasets`)."""
    from modeler_project import dataset_register, evidence_register
    from modeler_project.artifacts import ArtifactKind
    from modeler_project.dataroom.withheld import withheld_of

    plan = plan_publication(view, by=by, ws=ws, hidden=hidden)
    if plan.blocked:
        raise ValueError("not sent to the model: " + " · ".join(plan.blocked))
    pub = publication or "(no id)"
    sent = f"sent from the Data room (publication {pub}): {reason}"
    written: dict[str, Any] = {"evidence": 0, "datasets": 0, "skipped": 0, "superseded": 0,
                               "superseded_evidence": [], "superseded_datasets": []}
    # the CPF ids a slot choice from a file withheld since held (T62): the room's value, rejected as "not chosen" when the
    # person chose there, is sent again in its place (else the id would be left with no value)
    freed = {parameters.canonical(i.target) for i in chosen_since(ws, withheld_of(view, hidden))} if hidden else set()
    for item in plan.evidence:
        current = ws.latest(ArtifactKind.EVIDENCE, item.id)
        if current is not None:
            held = EvidenceItem.from_content(current.content)
            if held.state is EvidenceState.REJECTED and (held.decision_reason.startswith(SUPERSEDED) or (
                    parameters.canonical(item.target) in freed and held.decision_reason.startswith("not chosen"))):
                evidence_register.decide(ws, item.id, state=EvidenceState.ACCEPTED, reason=f"sent again: {sent}", by=by)
                written["evidence"] += 1
            else:
                written["skipped"] += 1
            continue
        proposed = evidence_register.propose(ws, item, actor=by, value_in_quote=bool(item.quote) or None)
        # a value with no unit (a pH, a shape factor) is its own PK-Sim value: the person sending it accepts it as such;
        # a value whose unit code cannot convert was refused by the plan
        unitless = proposed.value_pksim is None and isinstance(item.value, int | float) and not item.unit
        evidence_register.decide(ws, item.id, state=EvidenceState.ACCEPTED, reason=sent, by=by,
                                 value_pksim=float(item.value) if unitless else None)  # type: ignore[arg-type]
        written["evidence"] += 1
    for dataset in plan.datasets:
        held_ds = dataset_register.dataset(ws, dataset.id)
        if held_ds is not None:
            if held_ds.state is EvidenceState.REJECTED and held_ds.decision_reason.startswith(SUPERSEDED):
                dataset_register.decide_dataset(ws, dataset.id, state=EvidenceState.ACCEPTED, reason=f"sent again: {sent}",
                                                by=by)
                written["datasets"] += 1
            else:
                written["skipped"] += 1
            continue
        dataset_register.propose_dataset(ws, dataset, actor=by)
        dataset_register.decide_dataset(ws, dataset.id, state=EvidenceState.ACCEPTED, reason=sent, by=by)
        written["datasets"] += 1
    # what this send replaces: the Data room's earlier items of the same targets and studies (nothing else is touched)
    superseded = f"{SUPERSEDED} {pub}"
    targets, ids = {e.target for e in plan.evidence}, {e.id for e in plan.evidence}
    for old in evidence_register.items(ws):
        if from_data_room(old.id) and old.target in targets and old.id not in ids and old.state is not EvidenceState.REJECTED:
            evidence_register.decide(ws, old.id, state=EvidenceState.REJECTED, reason=superseded, by=by)
            written["superseded_evidence"].append(old.id)
    studies, ds_ids = {str(d.study["study_id"]) for d in plan.datasets}, {d.id for d in plan.datasets}
    for old_ds in dataset_register.datasets(ws):
        if (from_data_room(old_ds.id) and str(old_ds.study.get("study_id")) in studies and old_ds.id not in ds_ids
                and old_ds.state is not EvidenceState.REJECTED):
            dataset_register.decide_dataset(ws, old_ds.id, state=EvidenceState.REJECTED, reason=superseded, by=by)
            written["superseded_datasets"].append(old_ds.id)
    if hidden:
        # D-15 (T61): a dataset an earlier send wrote for a study blinded since, and a value it wrote from a file withheld
        # since, are no longer accepted (a send after the MAP is signed accepts them again)
        withheld = withheld_of(view, hidden)
        for old_ds in blinded_since(ws, withheld, hidden):
            dataset_register.decide_dataset(ws, old_ds.id, state=EvidenceState.REJECTED,
                                            reason=f"{superseded}: {BLINDED_SINCE}", by=by)
            written["superseded_datasets"].append(old_ds.id)
        for old in withheld_since(ws, withheld):
            evidence_register.decide(ws, old.id, state=EvidenceState.REJECTED, reason=f"{superseded}: {WITHHELD_SINCE}",
                                     by=by)
            written["superseded_evidence"].append(old.id)
        # a value chosen in the slot review from a file withheld since (T62): rejected through the register (audited);
        # once the MAP is signed the person chooses it again in the review
        for old in chosen_since(ws, withheld):
            evidence_register.decide(ws, old.id, state=EvidenceState.REJECTED, reason=f"{superseded}: {CHOSEN_SINCE}", by=by)
            written["superseded_evidence"].append(old.id)
    written["superseded"] = len(written["superseded_evidence"]) + len(written["superseded_datasets"])
    return written
