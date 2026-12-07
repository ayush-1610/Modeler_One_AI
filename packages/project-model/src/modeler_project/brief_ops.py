"""Operations on the brief shared by the API, the agent and the tests: who may change a field, identity resolution,
and storing the brief (BRIEF/main): this module is the kind's one writer (phase 6e, rule B3).

Human decisions are never overwritten by an agent pass: a field a person entered, edited, confirmed or marked not
applicable is *locked* (the same convention as `userLocked` on the planning canvas). An agent may fill or refresh
only fields that are missing or that an agent or a database filled before.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any

from modeler_project.artifacts import ArtifactKind, ArtifactRef, ArtifactVersion
from modeler_project.brief import (
    Citation,
    FieldRecord,
    FieldStatus,
    ProjectBrief,
    add_question,
    coerce,
    definition_of,
    parse_path,
    set_record,
)
from modeler_project.identity import IdentityError, PubChemRecord, fetch_pubchem, from_smiles, mw_agrees, salt_of
from modeler_project.workspace import Workspace

BRIEF_ID = "main"

HUMAN_STATUSES = frozenset({FieldStatus.ENTERED, FieldStatus.EDITED, FieldStatus.CONFIRMED, FieldStatus.NOT_APPLICABLE})
# Fields only a person may set (ICH M15 ratings are human-only; the tier is confirmed by a person; why a person's rating
# differs from the agent's suggestion is the person's word, never the agent's).
HUMAN_ONLY = frozenset({"acceptance.tier", "m15.influence_rating", "m15.consequence_rating", "m15.influence_differs",
                        "m15.consequence_differs"})
# Fields an agent may only draft (DRAFTED: not a value until a person confirms or changes it): why the stricter of the
# model risks two different ratings admit fits (the owner, 2026-11-06: the stricter tier pre-selected, with the agent's
# reason).
AGENT_DRAFT_ONLY = frozenset({"m15.risk_justification"})
# Sub-fields only one code writer sets, and that writer (`brief_from_room.CODE`, which this module cannot import:
# `pm/brief_from_room.py` imports it).
CODE_KEPT = {("scenarios", "studies"): "code:data-room"}


def _refuse_code_kept(path: str, *, but: str | None = None) -> None:
    """A `CODE_KEPT` sub-field is refused, unless `but` is its code writer (`agent_set` passes its `by`)."""
    group, _index, sub = parse_path(path)
    writer = CODE_KEPT.get((group, sub)) if group else None
    if writer is not None and but != writer:
        raise EditError(f"{path}: kept by code from the Data room")


def locked(brief: ProjectBrief, path: str) -> bool:
    return brief.get(path).status in HUMAN_STATUSES


class EditError(ValueError):
    pass


def edit_field(brief: ProjectBrief, path: str, *, value: Any = None, unit: str | None = None, status: FieldStatus,
               note: str = "", by: str, citations: tuple[Citation, ...] | None = None,
               decision: str | None = None) -> ProjectBrief:
    """A person's change to one field: EDITED (new value), CONFIRMED (kept), NOT_APPLICABLE or MISSING (cleared).
    No reason is asked (D-27, `p1-why` dropped): the record keeps who changed it and when, and the audit trail the
    value before and after; a note, when given, is kept with the value. Open questions on the field are answered by
    the change, except by clearing it. `citations`: None keeps the current ones, () clears them, a tuple replaces them
    (CONFIRMED takes a tuple too). `decision` is the Data room decision id the value mirrors (P6): EDITED and
    CONFIRMED set it, CONFIRMED otherwise keeps it, and an edit without one, N/A or MISSING drops it. A `CODE_KEPT`
    sub-field is refused whoever `by` is (the note §3.1): only `agent_set` by its code writer sets it."""
    if status not in (FieldStatus.EDITED, FieldStatus.CONFIRMED, FieldStatus.NOT_APPLICABLE, FieldStatus.MISSING):
        raise EditError(f"{path}: a person sets EDITED, CONFIRMED, NOT_APPLICABLE or MISSING, not {status}")
    definition = definition_of(path)
    _refuse_code_kept(path)
    current = brief.get(path)
    now = datetime.now(UTC)
    if status is FieldStatus.CONFIRMED:
        if current.status is FieldStatus.MISSING:
            raise EditError(f"{path}: nothing to confirm; enter a value instead")
        update: dict[str, Any] = {"status": FieldStatus.CONFIRMED, "by": by, "at": now, "note": note or current.note}
        if citations is not None:
            update["citations"] = citations
        if decision is not None:
            update["decision"] = decision
        record = current.model_copy(update=update)
    elif status is FieldStatus.EDITED:
        try:
            coerced = coerce(definition, value)
        except ValueError as exc:
            raise EditError(str(exc)) from exc
        if coerced in (None, "", []):
            raise EditError(f"{path}: an edit needs a value (use MISSING to clear it)")
        record = FieldRecord(value=coerced, unit=unit or definition.unit, status=FieldStatus.EDITED,
                             citations=current.citations if citations is None else citations, confidence=None,
                             note=note, by=by, at=now, decision=decision)
    else:
        record = FieldRecord(status=status, note=note, by=by, at=now)
    brief = set_record(brief, path, record)
    if status is FieldStatus.MISSING:
        return brief
    answer = {FieldStatus.EDITED: f"set to {record.value} by {by}", FieldStatus.CONFIRMED: f"confirmed by {by}",
              FieldStatus.NOT_APPLICABLE: f"marked not applicable by {by}"}[status]
    questions = tuple(q.model_copy(update={"status": "answered", "answer": answer})
                      if q.field == path and q.status == "open" else q for q in brief.questions)
    return brief.model_copy(update={"questions": questions})


def agent_set(brief: ProjectBrief, path: str, *, value: Any, unit: str | None, citations: tuple[Citation, ...],
              status: FieldStatus, confidence: str | None, by: str, note: str = "") -> ProjectBrief:
    """An agent's or a database's value for a field. Refused for locked and human-only fields."""
    if path in HUMAN_ONLY:
        raise EditError(f"{path} is set by a person only")
    if path in AGENT_DRAFT_ONLY and status is not FieldStatus.DRAFTED:
        raise EditError(f"{path} is drafted by an agent only; a person confirms or changes it")
    if locked(brief, path):
        raise EditError(f"{path} was set by a person ({brief.get(path).status}); agents do not overwrite it")
    definition = definition_of(path)
    _refuse_code_kept(path, but=by)
    try:
        coerced = coerce(definition, value)
    except ValueError as exc:
        raise EditError(str(exc)) from exc
    return set_record(brief, path, FieldRecord(value=coerced, unit=unit or definition.unit, status=status,
                                               citations=citations, confidence=confidence, note=note, by=by,
                                               at=datetime.now(UTC)))


def _quote_from(text: str, key: str) -> str | None:
    """The exact `"Key":value` span of a JSON answer, as it appears in the text."""
    match = re.search(rf'"{re.escape(key)}"\s*:\s*("(?:[^"\\]|\\.)*"|[-0-9.eE+]+)', text)
    return match.group(0) if match else None


def apply_pubchem(brief: ProjectBrief, record: PubChemRecord, *, doc_sha256: str, by: str) -> tuple[ProjectBrief, list[str]]:
    """Fill identity fields from a stored PubChem answer (RETRIEVED, each quoted from that answer)."""
    notes: list[str] = []
    for path, value, key in (
        ("drug.pubchem_cid", str(record.cid), "CID"),
        ("drug.smiles", record.smiles, "IsomericSMILES" if _quote_from(record.text, "IsomericSMILES") else "CanonicalSMILES"),
        ("drug.inchikey", record.inchikey, "InChIKey"),
    ):
        quote = _quote_from(record.text, key) or _quote_from(record.text, "SMILES")
        if not value or not quote:
            continue
        cite = Citation(doc_sha256=doc_sha256, page=1, quote=quote, locator=f"PubChem CID {record.cid}",
                        source="PubChem PUG REST")
        try:
            brief = agent_set(brief, path, value=value, unit=None, citations=(cite,), status=FieldStatus.RETRIEVED,
                              confidence="A", by=by)
        except EditError as exc:
            notes.append(str(exc))
    return brief, notes


def check_structure(brief: ProjectBrief, *, by: str) -> tuple[ProjectBrief, list[str]]:
    """RDKit cross-check (MS-01 §2.2): MW from the structure vs the stated or retrieved MW; halogen counts noted."""
    smiles = brief.value("drug.smiles")
    if not smiles:
        return brief, []
    notes: list[str] = []
    try:
        identity = from_smiles(str(smiles))
    except IdentityError as exc:
        return add_question(brief, "drug.smiles", f"{exc}. Correct the structure.", raised_by=by), [str(exc)]
    if identity.ambiguous:
        # several fragments left once the known counterions are removed (a pamoate): the drug is not guessed (T25)
        message = (f"the structure has more than one fragment ({', '.join(identity.counterions)} beside the largest): which is "
                   "the drug? Enter the free base's structure")
        return add_question(brief, "drug.smiles", message, raised_by=by), [message]
    halogens = ", ".join(f"{k} {v}" for k, v in identity.halogens.items() if v) or "none"
    note = f"from the structure (RDKit): {identity.formula}, MW {identity.mw:g} g/mol, halogens {halogens}"
    if identity.salt_mw is not None:
        # a salt's structure (PubChem's record of "<drug> hydrochloride"): the free base is its parent (T25)
        note += f"; the free base of the salt in the structure (MW {identity.salt_mw:g}, without {', '.join(identity.counterions)})"
        if brief.value("drug.mw_salt") is None and not locked(brief, "drug.mw_salt"):
            brief = set_record(brief, "drug.mw_salt", FieldRecord(
                value=identity.salt_mw, unit="g/mol", status=FieldStatus.COMPUTED, confidence="A",
                note=f"the whole structure (RDKit): {smiles}", by=by, at=datetime.now(UTC)))
    stated = brief.value("drug.mw_free_base")
    salt = None if stated is None else (
        "the structure's salt" if identity.salt_mw is not None and mw_agrees(float(stated), identity.salt_mw)
        else salt_of(float(stated), identity.mw))
    if stated is None and not locked(brief, "drug.mw_free_base"):
        brief = set_record(brief, "drug.mw_free_base", FieldRecord(
            value=identity.mw, unit="g/mol", status=FieldStatus.COMPUTED, confidence="A", note=note, by=by,
            at=datetime.now(UTC)))
    elif salt is not None and not locked(brief, "drug.mw_free_base"):
        # the free base's MW never takes a salt's (T25): an agent's or a database's "free base" value that is the
        # salt's moves to the salt's field, and the base's comes from the structure
        message = (f"the molecular weight {float(stated):g} g/mol given as the free base's is the salt's ({salt}); the free "
                   f"base's is {identity.mw:g} from the structure")
        if not locked(brief, "drug.mw_salt") and (brief.value("drug.mw_salt") is None
                                                  or brief.get("drug.mw_salt").status is FieldStatus.COMPUTED):
            # the cited value is kept as the salt's, its citation with it (over one computed from the structure)
            brief = set_record(brief, "drug.mw_salt", brief.get("drug.mw_free_base").model_copy(
                update={"note": message, "by": by, "at": datetime.now(UTC)}))
        brief = set_record(brief, "drug.mw_free_base", FieldRecord(
            value=identity.mw, unit="g/mol", status=FieldStatus.COMPUTED, confidence="A", note=f"{note}; {message}", by=by,
            at=datetime.now(UTC)))
        notes.append(message)
    elif stated is not None and not mw_agrees(float(stated), identity.mw):
        message = (f"the stated molecular weight {float(stated):g} g/mol differs from the structure's {identity.mw:g}: a salt "
                   "form, a different compound, or a typo?")
        if salt is not None:
            message = f"the stated molecular weight {float(stated):g} g/mol is the salt's ({salt}); the free base's is {identity.mw:g}"
        brief = add_question(brief, "drug.mw_free_base", message, raised_by=by)
        notes.append(message)
    else:
        notes.append(note)
    return brief, notes


def resolve_identity(brief: ProjectBrief, *, store_record: Callable[[PubChemRecord], str], by: str,
                     fetch: Callable[[str], PubChemRecord] = fetch_pubchem) -> tuple[ProjectBrief, list[str]]:
    """PubChem lookup by drug name (stored as a retrieved record via `store_record`, which returns its sha), then the
    structure check. A lookup that fails is a note, not an error: the identity can be entered by hand."""
    notes: list[str] = []
    try:
        record = fetch(brief.drug_name)
    except IdentityError as exc:
        notes.append(str(exc))
    else:
        brief, more = apply_pubchem(brief, record, doc_sha256=store_record(record), by=by)
        notes.extend(more)
    brief, more = check_structure(brief, by=by)
    return brief, notes + more


def summary(brief: ProjectBrief) -> dict[str, Any]:
    """Counts by status, for the agent and the page header."""
    counts: dict[str, int] = {}
    for record in list(brief.fields.values()) + [r for items in brief.groups.values() for item in items for r in item.values()]:
        counts[record.status.value] = counts.get(record.status.value, 0) + 1
    return {"by_status": counts, "groups": {g: len(items) for g, items in brief.groups.items()},
            "open_questions": sum(q.status == "open" for q in brief.questions)}


def save_brief(ws: Workspace, brief: ProjectBrief, *, actor: str, reason: str,
               derived_from: Iterable[ArtifactRef] | None = None) -> ArtifactVersion:
    """Store `brief` as the brief's next version. It keeps the current version's provenance (the documents it was read
    from) unless `derived_from` names it anew."""
    if derived_from is None:
        latest = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
        derived_from = latest.derived_from if latest else ()
    return ws.commit(ArtifactKind.BRIEF, BRIEF_ID, brief.to_content(), derived_from=derived_from, actor=actor, reason=reason)
