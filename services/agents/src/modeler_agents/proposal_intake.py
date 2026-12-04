"""Agent A1 · Proposal Intake (plan §14.2, T-41): fill the fixed Project Brief from the technical proposal.

The model reads the uploaded documents through tools and proposes one field at a time. Deterministic code checks every
proposal before it enters the brief: the field exists, the value fits the field (enum, number, list), the quote is
found verbatim on the cited page, and the field is not locked by a person. A rejection is returned to the model with
its reason, so it can correct the citation or move on. What no document states is marked MISSING with a question;
nothing is inferred, with two exceptions:
- the ICH M15 draft (page review 1, the owner's decisions 1b and 4 of 2026-10-29): from the question of interest and
  context of use, the agent suggests the model influence and the decision consequence, each with why. Start shows the
  suggested ratings pre-selected, with the reasons (the owner, 2026-11-05, reversing 2026-10-29); the ratings that count
  and the risk tier stay a person's, saved by the person;
- the fields a proposal usually implies rather than states (plan 2026-11-05 §3.4, build D): the question of interest,
  the context of use, the applications, the formulation types and each scenario's route, proposed with the quote that
  implies them and why (`propose_implied`).
Every draft is DRAFTED: not a value until a person confirms or changes it, and Start waits on it until then.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_intake.citations import quote_appears_in, value_stated_in_quote
from modeler_project.brief import (
    FIELDS,
    GROUPS,
    RATINGS,
    SECTIONS,
    BriefPathError,
    Citation,
    FieldStatus,
    ProjectBrief,
    add_question,
    definition_of,
    parse_path,
)
from modeler_project.brief_ops import CODE_KEPT, HUMAN_ONLY, EditError, agent_set, locked, summary
from modeler_project.documents import document_record
from pbpk_domain.m15 import Rating, allowed_model_risk


class DocumentSource(Protocol):
    def documents(self) -> list[Any]: ...  # DOCUMENT artifact versions (content: name, sha256, n_pages, role)

    def page_text(self, doc_sha256: str, page: int) -> str | None: ...

    def search(self, query: str, max_results: int = 8) -> list[Any]: ...


# The suggested ratings, and why the stricter of two admitted model risks fits, come only from draft_risk_assessment,
# never from a quote
DRAFT_ONLY = frozenset({"m15.influence_suggested", "m15.consequence_suggested", "m15.risk_justification"})
# What a proposal usually implies rather than states (build D): proposed with the quote that implies it, and why
IMPLIED = ("qoi.text", "qoi.context_of_use", "qoi.applications", "scope.formulation_types", "drug.modality",
           "scope.pbpk_model", "scope.site_of_action")
IMPLIED_IN_GROUPS = {("scenarios", "route")}


def implied(path: str) -> bool:
    """Whether the agent may propose the field from what the documents imply (`propose_implied`)."""
    if path in IMPLIED:
        return True
    group, _index, name = parse_path(path)
    return group is not None and (group, name) in IMPLIED_IN_GROUPS


def _catalog_text() -> str:
    """The fields the agent may fill: every field but the ones only a person sets (the ICH M15 ratings and risk) and the
    suggested ratings, which come from the draft."""
    lines = []
    for code, title in SECTIONS.items():
        scalar = [f for f in FIELDS if f.section == code and f.id not in HUMAN_ONLY | DRAFT_ONLY]
        groups = [g for g in GROUPS if g.section == code]
        if not scalar and not groups:
            continue
        lines.append(f"## {code} {title}")
        for f in scalar:
            opts = f" one of: {', '.join(f.options)}" if f.options else ""
            unit = f" [{f.unit}]" if f.unit else ""
            lines.append(f"- {f.id} ({f.kind}{unit}{', required' if f.required else ''}): {f.label}.{opts}")
        for g in groups:
            lines.append(f"- {g.id}[i] — {g.label}, one entry per item, i = 0, 1, 2 …")
            for f in g.fields:
                if (g.id, f.id) in CODE_KEPT:  # set by code only; keeps the prompt (and A1's cache key) as before
                    continue
                opts = f" one of: {', '.join(f.options)}" if f.options else ""
                unit = f" [{f.unit}]" if f.unit else ""
                lines.append(f"  - {g.id}[i].{f.id} ({f.kind}{unit}): {f.label}.{opts}")
    return "\n".join(lines)


SYSTEM_PROMPT = """You prepare the Project Brief of a PBPK / population-PK modeling project from the client's technical proposal and the other uploaded documents. The model will be built in PK-Sim and may be submitted to regulators, so a PBPK scientist reviews every field you fill.

Rules:
- Extract only what the documents state. Every value needs a quote copied exactly from the cited page (at least 12 characters) that contains or directly states the value. If a field is not stated, call mark_missing with a short question for the reviewer instead of guessing.
- Use exactly the field paths and option values listed below. For lists of things (products, scenarios, populations, data_plan), use one index per item, starting at 0, and fill the item's required sub-fields first.
- The data plan (data_plan[i]) records every statement about who provides which data: the client, the literature, the sponsor, or nobody yet; with its category and purpose (model building, internal validation, external validation, application verification).
- Doses and strengths are numbers with their unit as stated (e.g. value 50, unit mg). Keep the unit the document uses.
- Some fields are usually implied by a proposal rather than stated as such: the question of interest (qoi.text), the context of use (qoi.context_of_use), the applications (qoi.applications), the formulation types (scope.formulation_types) and each scenario's route (scenarios[i].route). When a document states one, use propose_field. When it only implies one, call propose_implied with the quote that implies it and, in one or two sentences, why (e.g. "to support a waiver of the 25 mg strength" implies a biowaiver application; "oral film-coated tablets" implies the oral route and an immediate-release tablet). Propose only what a reviewer would read the same way from the quote; a person confirms or changes every implied value. If nothing implies a field, mark it missing.
- Never propose the ICH M15 ratings, the risk tier or acceptance.tier with propose_field: people decide those. Once qoi.text and qoi.context_of_use are recorded, call draft_risk_assessment once. Suggest the model influence (how much the model's evidence weighs in the decision: low when other evidence decides, high when the model is the main evidence, e.g. in place of a clinical study) and the decision consequence (what a wrong decision would mean for patients: low when it would do no harm, high when it could seriously harm them). Explain each in one or two plain sentences built from the question and context of use. A person confirms or changes the draft. When the two ratings differ, Start pre-selects the stricter model risk (the higher of the two): give why_this_tier, why that tier fits this question, in one or two plain sentences.
- Do not repeat a field that was RECORDED unless a document states a different value; then propose it again with the new quote and say why in the note.
- When a proposal is REJECTED, fix it from the page text (exact quote, correct page, valid option) or move on.
- Work document by document: list_documents, then read pages; search_documents helps to find specific facts. Call several tools in one turn whenever you can (e.g. propose every field you found on a page together). Finish with a short summary of what was filled, what is missing, and any contradictions between documents.

The brief's fields:
""" + _catalog_text()


@dataclass
class IntakeContext:
    library: DocumentSource
    brief: ProjectBrief
    actor: str                       # "agent:<run id>"
    accepted: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)


def _reject(ctx: IntakeContext, code: str, path: str, message: str) -> str:
    ctx.rejected.append({"code": code, "path": path, "message": message})
    return f"REJECTED {code}: {message}"


def propose_field(ctx: IntakeContext, *, path: str, value: Any, quote: str, doc_sha256: str, page: int,
                  unit: str = "", locator: str = "", note: str = "") -> str:
    try:
        parse_path(path)
    except BriefPathError as exc:
        return _reject(ctx, "UNKNOWN_FIELD", path, str(exc))
    if path in HUMAN_ONLY:
        return _reject(ctx, "HUMAN_ONLY", path, "this field is set by a person; extract the description fields instead")
    if path in DRAFT_ONLY:
        return _reject(ctx, "DRAFT_ONLY", path, "suggest the ratings with draft_risk_assessment")
    if locked(ctx.brief, path):
        return _reject(ctx, "LOCKED", path, "a person already set this field; it is not changed by the agent")
    page_text = ctx.library.page_text(doc_sha256, int(page))
    if page_text is None:
        return _reject(ctx, "UNKNOWN_PAGE", path, "no such document page; use list_documents and read_page")
    if not quote_appears_in(page_text, quote):
        return _reject(ctx, "INVALID_CITATION", path,
                       "the quote was not found verbatim on that page (min. 12 characters); copy it exactly")
    definition = definition_of(path)
    confidence = "A"
    notes = [note] if note else []
    if definition.kind == "number":
        try:
            number = float(str(value).replace(",", "").split()[0])
        except (ValueError, IndexError):
            return _reject(ctx, "INVALID_VALUE", path, f"{value!r} is not a number")
        if not value_stated_in_quote(number, quote):
            confidence = "B"
            notes.append("the number is not written literally in the quote")
    cite = Citation(doc_sha256=doc_sha256, page=int(page), quote=quote, locator=locator,
                    source=_doc_name(ctx.library, doc_sha256))
    try:
        ctx.brief = agent_set(ctx.brief, path, value=value, unit=unit or None, citations=(cite,),
                              status=FieldStatus.EXTRACTED, confidence=confidence, by=ctx.actor, note="; ".join(notes))
    except (EditError, BriefPathError) as exc:
        return _reject(ctx, "INVALID_VALUE", path, str(exc))
    ctx.accepted.append({"path": path, "value": value, "unit": unit, "doc": doc_sha256, "page": page})
    return f"RECORDED {path}" + (" (confidence B: number not literal in the quote)" if confidence == "B" else "")


def propose_implied(ctx: IntakeContext, *, path: str, value: Any, quote: str, doc_sha256: str, page: int, why: str,
                    locator: str = "") -> str:
    """A field the documents imply rather than state (build D): the quote that implies it is checked on its page, the value
    against the field, and why is required. Written DRAFTED, for a person to confirm or change; a field a person set or a
    document states (EXTRACTED) is kept."""
    try:
        parse_path(path)
    except BriefPathError as exc:
        return _reject(ctx, "UNKNOWN_FIELD", path, str(exc))
    if not implied(path):
        return _reject(ctx, "NOT_IMPLIED", path, "only the question of interest, context of use, applications, formulation "
                                                 "types and scenario routes are proposed from what a document implies; "
                                                 "use propose_field with a quote that states the value")
    if locked(ctx.brief, path) or ctx.brief.get(path).status is FieldStatus.EXTRACTED:
        return _reject(ctx, "KEPT", path, "a person set this field, or a document states it: it is kept")
    if len(why.strip()) < 20:
        return _reject(ctx, "NO_REASON", path, "say why the quote implies the value, in a sentence or two (at least 20 "
                                               "characters)")
    page_text = ctx.library.page_text(doc_sha256, int(page))
    if page_text is None:
        return _reject(ctx, "UNKNOWN_PAGE", path, "no such document page; use list_documents and read_page")
    if not quote_appears_in(page_text, quote):
        return _reject(ctx, "INVALID_CITATION", path,
                       "the quote was not found verbatim on that page (min. 12 characters); copy it exactly")
    cite = Citation(doc_sha256=doc_sha256, page=int(page), quote=quote, locator=locator,
                    source=_doc_name(ctx.library, doc_sha256))
    try:
        ctx.brief = agent_set(ctx.brief, path, value=value, unit=None, citations=(cite,), status=FieldStatus.DRAFTED,
                              confidence=None, by=ctx.actor, note=f"proposed by the intake agent from what the document "
                                                                  f"implies: {why.strip()}")
    except (EditError, BriefPathError) as exc:
        return _reject(ctx, "INVALID_VALUE", path, str(exc))
    ctx.accepted.append({"path": path, "value": value, "unit": "", "doc": doc_sha256, "page": page, "implied": True})
    return f"DRAFTED {path} (implied; a person confirms it)"


def draft_risk_assessment(ctx: IntakeContext, *, influence: str, how_the_model_is_used: str, consequence: str,
                          what_a_wrong_decision_means: str, why_this_tier: str = "") -> str:
    """The ICH M15 draft: the two ratings the agent suggests, with why, built from the question of interest and context of
    use already in the brief and citing their quotes. When the two differ, ICH M15 admits any model risk between them;
    Start pre-selects the stricter (the owner, 2026-11-06) and the agent says why it fits (`why_this_tier`, drafted into
    `m15.risk_justification`). Checked whole before anything is written. A field a person set, or a description the
    proposal itself states (EXTRACTED), is kept."""
    basis = [ctx.brief.get(p) for p in ("qoi.text", "qoi.context_of_use")]
    if any(r.value in (None, "") for r in basis):
        return _reject(ctx, "NOTHING_TO_DRAFT_FROM", "m15.influence",
                       "record qoi.text and qoi.context_of_use first: the draft is built from them")
    drafts = [("m15.influence_suggested", influence), ("m15.consequence_suggested", consequence),
              ("m15.influence", how_the_model_is_used.strip()), ("m15.consequence", what_a_wrong_decision_means.strip())]
    for path, value in drafts[:2]:
        if value not in RATINGS:
            return _reject(ctx, "INVALID_VALUE", path, f"{value!r} is not one of {', '.join(RATINGS)}")
    for path, value in drafts[2:]:
        if len(value) < 20:
            return _reject(ctx, "INVALID_VALUE", path, "say why in a sentence or two (at least 20 characters)")
    admitted = [r.value for r in allowed_model_risk(Rating(influence), Rating(consequence))]
    if len(admitted) > 1:
        if len(why_this_tier.strip()) < 20:
            return _reject(ctx, "NO_TIER_REASON", "m15.risk_justification",
                           f"these ratings admit a model risk of {admitted[0]} to {admitted[-1]}, and Start pre-selects the "
                           f"stricter, {admitted[-1]}: say in why_this_tier, in a sentence or two, why it fits")
        drafts.append(("m15.risk_justification", why_this_tier.strip()))
    citations = tuple(c for r in basis for c in r.citations)
    note = "drafted by the intake agent from the question of interest and context of use; a person confirms it"
    written, kept = [], []
    for path, value in drafts:
        if locked(ctx.brief, path) or ctx.brief.get(path).status is FieldStatus.EXTRACTED:
            kept.append(path)
            continue
        ctx.brief = agent_set(ctx.brief, path, value=value, unit=None, citations=citations, status=FieldStatus.DRAFTED,
                              confidence=None, by=ctx.actor, note=note)
        written.append(path)
        ctx.accepted.append({"path": path, "value": value, "unit": "", "doc": "", "page": None})
    return (f"DRAFTED {', '.join(written) or 'nothing'}"
            + (f"; kept {', '.join(kept)} (set by a person or stated in a document)" if kept else ""))


def _doc_name(library: DocumentSource, sha: str) -> str:
    return next((r.name for r in map(document_record, library.documents()) if r.sha256 == sha), "")


def build_tools(ctx: IntakeContext) -> list[Tool]:
    def list_documents() -> str:
        rows = [f"{r.sha256} | {r.name} | role {r.role} | {r.n_pages} pages"
                for r in map(document_record, ctx.library.documents()) if r.role != "retrieved_record"]
        return "\n".join(rows) or "no documents"

    def read_page(doc_sha256: str, page: int) -> str:
        text = ctx.library.page_text(doc_sha256, int(page))
        return text if text is not None else "ERROR: no such document page"

    def search_documents(query: str, max_results: int = 8) -> str:
        hits = ctx.library.search(query, max(1, min(int(max_results), 20)))
        return "\n".join(f"{h.doc_sha256} p.{h.page} {h.title}: {h.snippet}" for h in hits) or "no matches"

    def brief_status() -> str:
        filled = {}
        for f in FIELDS:
            record = ctx.brief.fields.get(f.id)
            if record is not None and record.status is not FieldStatus.MISSING:
                filled[f.id] = f"{record.status.value}: {record.value}"
        groups = {g: len(items) for g, items in ctx.brief.groups.items()}
        return json.dumps({"filled": filled, "group_counts": groups, **summary(ctx.brief)}, default=str)

    def mark_missing(path: str, question: str) -> str:
        try:
            group, _index, sub = parse_path(path)
        except BriefPathError as exc:
            return f"REJECTED UNKNOWN_FIELD: {exc}"
        if (group, sub) in CODE_KEPT:       # set by code only, never asked for (as `propose_field` rejects it)
            return _reject(ctx, "INVALID_VALUE", path, f"{path}: kept by code from the Data room")
        if ctx.brief.value(path) is not None:
            return "IGNORED: that field already has a value"
        ctx.brief = add_question(ctx.brief, path, question, raised_by=ctx.actor)
        return f"QUESTION RECORDED for {path}"

    string = {"type": "string"}
    return [
        Tool("list_documents", "List the uploaded documents (sha256, name, role, number of pages).",
             {"type": "object", "properties": {}}, list_documents),
        Tool("read_page", "Return the text of one page of a document.",
             {"type": "object", "properties": {"doc_sha256": string, "page": {"type": "integer"}},
              "required": ["doc_sha256", "page"]}, read_page),
        Tool("search_documents", "Keyword search over every page of every uploaded document.",
             {"type": "object", "properties": {"query": string, "max_results": {"type": "integer"}}, "required": ["query"]},
             search_documents),
        Tool("brief_status", "Which brief fields are filled, how many items each list has, open questions.",
             {"type": "object", "properties": {}}, brief_status),
        Tool("propose_field", "Propose the value of one brief field with a verbatim quote from the cited page.",
             {"type": "object", "properties": {
                 "path": {"type": "string", "description": "field path, e.g. drug.salt_form or products[0].role"},
                 "value": {"type": "string", "description": "the value; for lists, items separated by ';'"},
                 "unit": string, "quote": string, "doc_sha256": string, "page": {"type": "integer"},
                 "locator": {"type": "string", "description": "e.g. Table 2, Section 3.1"}, "note": string},
              "required": ["path", "value", "quote", "doc_sha256", "page"]},
             lambda **kw: propose_field(ctx, **kw)),
        Tool("propose_implied",
             "Propose a field the documents imply rather than state (question of interest, context of use, applications, "
             "formulation types, a scenario's route), with the quote that implies it and why. A draft: a person confirms it.",
             {"type": "object", "properties": {
                 "path": {"type": "string", "description": "qoi.text, qoi.context_of_use, qoi.applications, "
                                                           "scope.formulation_types or scenarios[i].route"},
                 "value": {"type": "string", "description": "the value; for lists, items separated by ';'"},
                 "quote": string, "doc_sha256": string, "page": {"type": "integer"},
                 "why": {"type": "string", "description": "why the quote implies this value, in a sentence or two"},
                 "locator": string},
              "required": ["path", "value", "quote", "doc_sha256", "page", "why"]},
             lambda **kw: propose_implied(ctx, **kw)),
        Tool("mark_missing", "Record that a field is not stated in any document, with a question for the reviewer.",
             {"type": "object", "properties": {"path": string, "question": string}, "required": ["path", "question"]},
             mark_missing),
        Tool("draft_risk_assessment",
             "Suggest the ICH M15 model influence and decision consequence, each with why, from the recorded question of "
             "interest and context of use; when they differ, why the stricter model risk fits. A draft only: a person "
             "confirms or changes it.",
             {"type": "object", "properties": {
                 "influence": {"type": "string", "enum": list(RATINGS)},
                 "how_the_model_is_used": {"type": "string", "description": "why the model's influence is rated so"},
                 "consequence": {"type": "string", "enum": list(RATINGS)},
                 "what_a_wrong_decision_means": {"type": "string", "description": "why the consequence is rated so"},
                 "why_this_tier": {"type": "string", "description": "when the two ratings differ: why the stricter model "
                                                                    "risk (the higher of the two) fits"}},
              "required": ["influence", "how_the_model_is_used", "consequence", "what_a_wrong_decision_means"]},
             lambda **kw: draft_risk_assessment(ctx, **kw)),
    ]


@dataclass
class IntakeOutcome:
    status: str
    brief: ProjectBrief
    accepted: list[dict[str, Any]]
    rejected: list[dict[str, Any]]
    summary: str
    usage: dict[str, int]
    error: str = ""
    # LLM_UNAVAILABLE's kind (`llm.failure_kind`: key, model, request, daily, context, timeout, connect, server), kept in
    # the run's record so a page says what to fix from the kind, not from the wording (plan 2026-11-28-one-journey P21)
    failure: str = ""


# After the general read, one short conversation per group of Start fields still empty, the proposal's text given in the
# message (the owner, 2026-11-06: everything Start needs proposed and pre-selected; a long open task loses fields)
PASSES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("the question", ("qoi.text", "qoi.context_of_use", "qoi.applications")),
    ("the product and how it is given", ("scope.formulation_types", "scenarios[*].route")),
    ("what is modelled", ("drug.modality", "scope.pbpk_model", "scope.site_of_action")),
    # what the proposal states of the drug's disposition (the owner, 2026-11-07): stated, never implied
    ("the drug's disposition", ("drug.bcs_class", "scope.pathways", "scope.pathways_stated", "scope.nonlinearity",
                                "scope.ehc")),
)
PASS_TURNS = 6
TEXT_LIMIT = 12_000      # characters of the proposal given in a pass's message (a local model's context is short)


def _empty(ctx: IntakeContext, path: str) -> bool:
    record = ctx.brief.get(path)
    return (not locked(ctx.brief, path) and record.status is not FieldStatus.NOT_APPLICABLE
            and record.value in (None, "", []))


def _paths(ctx: IntakeContext, paths: tuple[str, ...]) -> list[str]:
    routes = [f"scenarios[{i}].route" for i in range(max(1, len(ctx.brief.groups.get("scenarios", ()))))]
    return [q for p in paths for q in (routes if p == "scenarios[*].route" else [p]) if _empty(ctx, q)]


def _proposal_text(ctx: IntakeContext) -> str:
    """The proposal's pages, each headed with what a citation needs (the document's sha256 and the page)."""
    records = [r for r in map(document_record, ctx.library.documents()) if r.role != "retrieved_record"]
    chunks, size = [], 0
    for record in [r for r in records if r.role == "proposal"] or records:
        for number in range(1, record.n_pages + 1):
            text = (ctx.library.page_text(record.sha256, number) or "").strip()
            if not text or size >= TEXT_LIMIT:
                continue
            text = text[: TEXT_LIMIT - size]
            chunks.append(f"[{record.name} | doc_sha256 {record.sha256} | page {number}]\n{text}")
            size += len(text)
    return "\n\n".join(chunks)


def _field_line(path: str) -> str:
    definition = definition_of(path)
    options = f" (one of: {', '.join(definition.options)})" if definition.options else ""
    return f"- {path}: {definition.label}{options}"


def _pass_message(ctx: IntakeContext, title: str, paths: list[str], text: str) -> str:
    return (f"Drug: {ctx.brief.drug_name}.\n\nThe proposal's text, page by page:\n{text}\n\n"
            f"Now fill {title}. These fields are still empty:\n" + "\n".join(map(_field_line, paths)) + "\n\n"
            "For each field: if the text states it, call propose_field with the exact quote; if the text implies it, call "
            "propose_implied with the exact quote and why; only if nothing in the text speaks to it, call mark_missing "
            "with a question. Quote the text exactly and cite the doc_sha256 and page shown above that page. Then stop.")


def _risk_message(ctx: IntakeContext) -> str:
    return (f"Drug: {ctx.brief.drug_name}. Question of interest: {ctx.brief.get('qoi.text').value}. Context of use: "
            f"{ctx.brief.get('qoi.context_of_use').value}.\n\nCall draft_risk_assessment once now: suggest the model "
            "influence and the decision consequence, each with why in one or two plain sentences, and, when the two "
            "differ, why the stricter model risk fits (why_this_tier). Then stop.")


# --- never redo (plan 2026-11-28 phase 3): the same documents read the same way are not read again ---------------------

# the tools whose accepted calls change the brief: what a reading leaves behind, kept in order and replayed
EFFECTS = ("propose_field", "propose_implied", "mark_missing", "draft_risk_assessment")
_BEFORE_RISK = "_before_risk"           # where code added its own reading before the ICH M15 draft
_NOT_DONE = ("REJECTED", "IGNORED", "ERROR")


def _recording(tools: list[Tool], calls: list[dict[str, Any]]) -> list[Tool]:
    """`tools` with each call of an effect tool that the brief took kept in `calls` (its name, arguments and the first
    word of its answer, which a replay must give again)."""
    def wrap(tool: Tool) -> Tool:
        def handler(**arguments: Any) -> str:
            said = tool.handler(**arguments)
            if not str(said).startswith(_NOT_DONE):
                calls.append({"tool": tool.name, "args": arguments, "said": str(said).split(" ", 1)[0]})
            return said
        return Tool(tool.name, tool.description, tool.parameters, handler)

    return [wrap(t) if t.name in EFFECTS else t for t in tools]


def _replayed(ctx: IntakeContext, calls: list[dict[str, Any]],
              before_risk: Callable[[ProjectBrief], ProjectBrief] | None) -> bool:
    """The calls applied again, in order, through the same tools (each checked again as when the model made it); False
    as soon as one is not taken as it was."""
    for call in calls:
        if call["tool"] == _BEFORE_RISK:
            if before_risk is not None:
                ctx.brief = before_risk(ctx.brief)
            continue
        tools = {t.name: t for t in build_tools(ctx)}
        said = str(tools[call["tool"]].handler(**call["args"]))
        if said.split(" ", 1)[0] != call["said"]:
            return False
    return True


def _intake_key(cache: Any, model: ChatModel, ctx: IntakeContext, *, user: str, context_note: str,
                before_risk: bool) -> Any:
    """Every input that can change A1's reading: the documents (each one's sha256, name, role and every page's text),
    the brief as A1 found it, the context note, the request (instructions, tools, first message), the passes, the model
    and its effort (R5)."""
    from modeler_agents.dataroom.stages import _answering
    from modeler_project.dataroom.answer_cache import AnswerKey, stable_sha256

    records = [document_record(v) for v in ctx.library.documents()]
    docs = [[r.sha256, r.name, r.role, r.n_pages,
             stable_sha256([ctx.library.page_text(r.sha256, n) for n in range(1, int(r.n_pages or 0) + 1)])]
            for r in records if r.role != "retrieved_record"]
    basis = stable_sha256(docs)
    m = _answering(model, "")
    effort = getattr(m, "effort", None) or getattr(m, "reasoning_effort", None) or ""
    return AnswerKey(tenant=cache.ws.tenant_id, stage="intake", prompt_version="A1", file_sha256=basis, path="",
                     reader="library pages", text_sha256=basis, model=f"{m.provider}/{m.model}",
                     endpoint=str(getattr(m, "base_url", "") or ""), effort=str(effort),
                     inputs={"brief": stable_sha256(_unstamped(ctx.brief.to_content())), "context_note": stable_sha256(context_note),
                             "passes": stable_sha256([PASSES, PASS_TURNS]), "before_risk": str(before_risk)},
                     request_sha256=stable_sha256({"system": SYSTEM_PROMPT, "user": user,
                                                   "tools": [t.schema() for t in build_tools(ctx)]}))


def _unstamped(value: Any) -> Any:
    """The brief as A1 reads it: without when and by whom each entry was written (a new project's brief is the same
    brief at another time)."""
    if isinstance(value, dict):
        return {k: _unstamped(v) for k, v in value.items() if k not in ("at", "by", "raised_by")}
    if isinstance(value, list):
        return [_unstamped(v) for v in value]
    return value


def run_proposal_intake(model: ChatModel, ctx: IntakeContext, *, context_note: str = "", max_turns: int = 80,
                        log_step: Callable[[dict[str, Any]], None] = lambda s: None,
                        before_risk: Callable[[ProjectBrief], ProjectBrief] | None = None,
                        cache: Any = None) -> IntakeOutcome:
    """The general read of the documents, then a short pass on each group of Start fields it left empty (`PASSES`),
    and the ICH M15 draft when it was not made: everything Start needs proposed, each checked by code. `before_risk`:
    what the caller adds to the brief before the ICH M15 draft (code's reading of what the agent left empty, so the draft
    has a question and a context of use to start from); the agent's own evaluation leaves it out."""
    user = (f"Drug: {ctx.brief.drug_name}.\n"
            + (f"Context from the person who started the project: {context_note}\n" if context_note else "")
            + "Fill the Project Brief from the uploaded documents. Start with list_documents.")
    # the same documents, brief and request read before by this model (a demo again, the proposal in a new project of
    # the company): its reading applied again, each call checked as it was (`cache`: the tenant's answer cache)
    key = _intake_key(cache, model, ctx, user=user, context_note=context_note,
                      before_risk=before_risk is not None) if cache is not None else None
    if key is not None and (hit := cache.get(key)) is not None:
        start, kept = ctx.brief, list(ctx.accepted)
        if _replayed(ctx, hit.answer.get("calls", []), before_risk):
            log_step({"type": "answer_reused", "from_project": hit.project, "from_run": hit.run, "key": key.digest()})
            return IntakeOutcome(status="COMPLETED", brief=ctx.brief, accepted=ctx.accepted, rejected=ctx.rejected,
                                 summary=("The same documents were read the same way in an earlier run: that reading "
                                          f"was applied again, each value checked again (no model call; {hit.author})."),
                                 usage={})
        ctx.brief, ctx.accepted[:], ctx.rejected[:] = start, kept, []    # not taken as it was: the model reads them
    calls: list[dict[str, Any]] = []
    outcome: LoopOutcome = run_tool_loop(model, system=SYSTEM_PROMPT, user=user, tools=_recording(build_tools(ctx), calls),
                                         max_turns=max_turns, log_step=log_step)
    notes, usage = [outcome.final_text], dict(outcome.usage)
    # the short passes run after a general read that ran out of turns too (they fill what it left); not when the model
    # could not be used at all
    usable = outcome.status != "LLM_UNAVAILABLE"
    text = _proposal_text(ctx) if usable else ""
    follow_ups: list[tuple[str, str]] = []
    for title, paths in PASSES:
        if text and (empty := _paths(ctx, paths)):
            follow_ups.append((title, _pass_message(ctx, title, empty, text)))
    for title, message in follow_ups:
        done = run_tool_loop(model, system=SYSTEM_PROMPT, user=message, tools=_recording(build_tools(ctx), calls),
                             max_turns=PASS_TURNS, log_step=log_step)
        notes.append(f"{title}: {done.final_text.strip()[:400]}")
        usage = {k: usage.get(k, 0) + done.usage.get(k, 0) for k in {*usage, *done.usage}}
    if before_risk is not None:
        ctx.brief = before_risk(ctx.brief)
    calls.append({"tool": _BEFORE_RISK})
    basis = [ctx.brief.get(p).value for p in ("qoi.text", "qoi.context_of_use")]
    if usable and all(v not in (None, "") for v in basis) and ctx.brief.get("m15.influence_suggested").value is None:
        done = run_tool_loop(model, system=SYSTEM_PROMPT, user=_risk_message(ctx), tools=_recording(build_tools(ctx), calls),
                             max_turns=4, log_step=log_step)
        notes.append(f"the model risk: {done.final_text.strip()[:400]}")
        usage = {k: usage.get(k, 0) + done.usage.get(k, 0) for k in {*usage, *done.usage}}
    # a whole reading the model finished, by the model the key names (not one a chain switched to): the next run's
    if key is not None and outcome.status == "COMPLETED" and outcome.answered_on == key.model:
        cache.put(key, {"calls": calls}, author=outcome.answered_by, identity=outcome.answered_on)
    return IntakeOutcome(status=outcome.status, brief=ctx.brief, accepted=ctx.accepted, rejected=ctx.rejected,
                         summary="\n".join(x for x in notes if x), usage=usage, error=outcome.error,
                         failure=outcome.failure)
