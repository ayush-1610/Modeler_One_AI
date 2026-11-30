"""Agent A2 · Literature Parameter Agent (plan §14.2, T-44): find measured values for the data plan's literature items.

Works like a literature-review scientist: searches open literature (Europe PMC), reads abstracts and open-access full
texts, and the documents the team uploaded, and proposes values with the exact quote, page and conditions. Every text
it reads is stored as a document first, so every proposal is checked by code against exactly that text (quote found
verbatim; numbers stated; requirement and target known; the misfiling rules of `evidence.file_check`). Code converts
units and grades confidence; values flow in without a per-item decision (D-27) and a person excludes what is wrong. A
paper that is not open access becomes an access request, never an unofficial copy.

The project's library comes first (docs/plans/2026-10-28-project-document-library.md, PR 3; the owner's answers 10 and
13): `search_literature` lists the library's matches before Europe PMC's and marks a paper the library already holds, a
paper already stored is read from the library and not fetched again, and everything an agent stores records where it
came from and whether its full text (open access only) or only its abstract is held.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from modeler_agents.llm import ChatModel, Tool, run_tool_loop
from modeler_agents.research_brief import (
    STATUS_TEXT,
    ProjectFacts,
    follow_up,
    hint_for,
    one_input,
    ordered,
    statuses,
    task,
)
from modeler_agents.sources import EuropePMC, SourceError
from modeler_agents.web_search import search_tool
from modeler_intake.citations import quote_appears_in, value_stated_in_quote
from modeler_project.documents import DocumentLibrary, Retrieval, document_record
from modeler_project.evidence import EvidenceItem, Extraction, Misfiling, SourceRef, SourceType, file_check, new_id
from modeler_project.evidence_register import propose, request_access
from modeler_project.requirements import RequirementItem
from modeler_project.workspace import Workspace

SYSTEM_PROMPT = """You find input values for a PBPK model built in PK-Sim that may be submitted to regulators. Work like a literature-review scientist: look for measured values in primary sources and record exactly where each value comes from.

Sources, most to least preferred: regulatory review documents (FDA clinical pharmacology / biopharmaceutics reviews, EMA assessment reports); peer-reviewed publications with measured data; the documents the team uploaded; curated databases. A value a database computed or predicted (e.g. a computed logP) is a prediction: propose it only when no measured value exists, with source_type PREDICTED.

Rules:
- This project's library comes first: search_documents before searching outside. search_literature also lists the library's matches first and marks the papers the library already holds; read those with read_page, they are not fetched again.
- Read before proposing: search_literature, then read_abstract or read_full_text (open access only: only an open-access full text is stored, any other paper is kept as its abstract), or search_documents / read_page for uploaded documents. Every proposal cites a document sha256 and page that you read, with a quote copied exactly from that page (at least 12 characters) containing the value.
- Use the requirement ids and targets listed by list_requirements. For a parameter of a specific enzyme or transporter use the concrete target (e.g. elim.hepatic.UGT1A9.clspec for a UGT1A9 intrinsic clearance; record the in vitro value with its unit, the IVIVE is done later by a person).
- Report values and units exactly as the source states them; do not convert, do not average. When sources disagree, propose each value separately.
- Record the conditions that give the value its meaning (species, matrix, method, concentration, pH, temperature, system, fu,inc, cell line, direction) in `conditions` as an object.
- Propose numbers, never sentences: "metabolised by UGT and CYP3A4" is not a value. A sentence that states a number ("Km = 290 µM") is proposed as that number with its unit, under the concrete parameter.
- Protein binding: give the number with the unit the source states it in: "% bound" when the source states binding ("30 % bound to plasma proteins"), "% unbound" or a fraction when it states the unbound fraction. Code computes fu.
- The fraction of a dose excreted unchanged in urine is elim.fe_urine (requirement REQ-elim.pathway), not PK-Sim's GFR fraction (elim.renal.gfr_fraction, a multiplier on filtration). The fraction metabolised by one pathway is elim.fm.<enzyme> (REQ-elim.fm).
- Databases such as DrugBank often list predicted values (e.g. ChemAxon pKa, ALOGPS logP and solubility): if the page says predicted, use source_type PREDICTED and conditions {"method": "predicted (<tool>)"}; for a pKa say which is acidic and which basic, as the page labels them.
- When a relevant paper is not open access, call request_full_text and continue with other sources.
- If web_search is available, use it to find primary sources (papers, regulatory reviews, labels) that Europe PMC does not
  reach. Each result page is stored; read it with read_page and quote from it. Never cite a value from a search result
  you have not read.
- Work through list_requirements in its order: missing inputs first, then conflicts, weak values and the client's values to cross-check; an input already covered by a measured value is worth a new source only if it is a regulatory or primary one.
- Search with the input's hints (list_requirements gives the terms that find it) and with every name of the drug the task gives (codes, synonyms). Prefer human values; record the species when it is not human.
- When nothing is found for an item after a reasonable search, call mark_not_found with what you searched. Every input ends with a proposed value or a mark_not_found.
- Call several tools in one turn whenever you can. Finish with a short summary per requirement: found, not found, conflicting."""


@dataclass
class ResearchContext:
    ws: Workspace
    library: DocumentLibrary
    requirements: list[RequirementItem]
    actor: str
    europe_pmc: EuropePMC
    facts: ProjectFacts | None = None      # the brief's facts the search needs (`research_brief.project_facts`)
    proposed: list[str] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    not_found: dict[str, str] = field(default_factory=dict)
    access_requests: list[str] = field(default_factory=list)
    papers: dict[str, Any] = field(default_factory=dict)   # id -> Paper seen in searches
    # the web search's transport: the platform's public-source cache (`public_cache`), None for the plain client
    web_transport: Any = None


def _target_allowed(requirement: RequirementItem, target: str) -> bool:
    base = requirement.target.split("{", 1)[0].rstrip(".")
    return target == requirement.target or target == base or target.startswith(base + ".")


def _reject(ctx: ResearchContext, code: str, message: str, **detail: Any) -> str:
    ctx.rejected.append({"code": code, "message": message, **detail})
    return f"REJECTED {code}: {message}"


def propose_value(ctx: ResearchContext, *, req_id: str, target: str, value: Any, unit: str = "", quote: str,
                  doc_sha256: str, page: int, source_type: str = "PUBLICATION", locator: str = "",
                  conditions: dict[str, Any] | str | None = None, note: str = "") -> str:
    requirement = next((r for r in ctx.requirements if r.req_id == req_id), None)
    if requirement is None:
        return _reject(ctx, "UNKNOWN_REQUIREMENT", "use a req_id from list_requirements", req_id=req_id)
    if not _target_allowed(requirement, target):
        return _reject(ctx, "WRONG_TARGET", f"{req_id} covers {requirement.target}", req_id=req_id, target=target)
    try:
        kind = SourceType(source_type)
    except ValueError:
        return _reject(ctx, "INVALID_SOURCE_TYPE", f"use one of {', '.join(s.value for s in SourceType)}")
    text = ctx.library.page_text(doc_sha256, int(page))
    if text is None:
        return _reject(ctx, "UNKNOWN_PAGE", "read the document first (read_abstract / read_full_text / read_page)")
    if not quote_appears_in(text, quote):
        return _reject(ctx, "INVALID_CITATION", "the quote was not found verbatim on that page; copy it exactly",
                       req_id=req_id)
    if isinstance(conditions, str):
        try:
            conditions = json.loads(conditions) if conditions.strip() else {}
        except json.JSONDecodeError:
            conditions = {"as stated": conditions}
    number: float | None
    try:
        number = float(str(value).replace(",", "").split()[0])
    except (ValueError, IndexError):
        number = None
    try:   # code rules on where a value is filed (redesign §4): values flow in without a per-item review (D-27)
        unit, filing_note = file_check(target, number if number is not None else str(value), unit or None, quote)
    except Misfiling as exc:
        return _reject(ctx, "MISFILED", str(exc), req_id=req_id, target=target)
    note = "; ".join(x for x in (note, filing_note) if x)
    doc = ctx.library.by_sha(doc_sha256)
    record = document_record(doc) if doc else None
    meta = record.note if record else ""
    paper = ctx.papers.get(meta.split("paper:", 1)[1].split()[0]) if "paper:" in meta else None
    source = SourceRef(doc_sha256=doc_sha256, page=int(page), locator=locator,
                       title=getattr(paper, "title", "") or (record.name if record else ""),
                       authors=getattr(paper, "authors", ""), year=getattr(paper, "year", None),
                       doi=getattr(paper, "doi", None), pmid=getattr(paper, "pmid", None))
    item = EvidenceItem(id=new_id(), req_id=req_id, target=target, value=number if number is not None else str(value),
                        unit=unit or None, source_type=kind, source=source, quote=quote, extraction=Extraction.TEXT,
                        conditions={str(k): str(v) for k, v in (conditions or {}).items()},
                        purpose=requirement.purpose or "model_building", provider="LITERATURE", note=note)
    stated = value_stated_in_quote(number, quote) if number is not None else None
    stored = propose(ctx.ws, item, actor=ctx.actor, requirement=requirement, value_in_quote=stated)
    ctx.proposed.append(stored.id)
    flags = f"; flags: {', '.join(stored.flags)}" if stored.flags else ""
    return f"RECORDED {stored.id} grade {stored.confidence}{flags}"


def reading_tools(ctx: ResearchContext, *, kinds: tuple[str, ...] = ("parameter", "formulation", "system")) -> list[Tool]:
    def list_requirements() -> str:
        """The inputs in the order to work on them, each with its status, what is known and where it is found."""
        from modeler_project.evidence_register import items

        mine = [r for r in ctx.requirements if r.kind in kinds]
        status = statuses(mine, items(ctx.ws))
        rows = []
        for r in ordered(mine, status):
            s = status[r.req_id]
            rows.append({"req_id": r.req_id, "label": r.label, "target": r.target, "unit_in_pksim": r.unit,
                         "record_conditions": list(r.conditions), "criticality": r.criticality,
                         "client_item_cross_check": r.cross_check, "status": s.status, "what_to_do": STATUS_TEXT[s.status],
                         "known": s.known, "search_hints": hint_for(r.target, r.label), "why": ", ".join(r.needed_for)})
        return json.dumps(rows)

    def held(paper: Any, kind: str | None = None):
        return ctx.library.held_paper(pmid=paper.pmid, pmcid=paper.pmcid, doi=paper.doi, held=kind)

    def shown(version: Any, prefix: str) -> str:
        record = document_record(version)
        first = ctx.library.page_text(record.sha256, 1) or ""
        return f"{prefix}doc_sha256 {record.sha256} pages {record.n_pages}\n--- page 1 ---\n{first}"

    def stored(version: Any, retrieval: Retrieval) -> str | None:
        """Record where a fetched text came from; a text a person withdrew is not used (None: it can be read)."""
        sha = document_record(version).sha256
        if (withdrawn := ctx.library.entry(sha).withdrawn) is not None:
            return f"WITHDRAWN: a person withdrew this document from the project ({withdrawn.reason}); do not use it"
        ctx.library.record_retrieval(sha, retrieval)
        return None

    def from_pmc(paper: Any, kind: str) -> Retrieval:
        url = f"https://doi.org/{paper.doi}" if paper.doi else f"https://europepmc.org/article/{paper.source}/{paper.id}"
        return Retrieval(source="Europe PMC", held=kind, url=url, doi=paper.doi or "", pmid=paper.pmid or "",  # type: ignore[arg-type]
                         pmcid=paper.pmcid or "", by=ctx.actor, at=datetime.now(UTC).isoformat())

    def search_literature(query: str, max_results: int = 10) -> str:
        """The project's library first (the owner's answer 10), then Europe PMC, marking the papers already held."""
        lines = [f"{h.doc_sha256} p.{h.page} {h.title}: {h.snippet}" for h in ctx.library.search(query, 5)]
        if lines:
            lines = ["In this project's library (read these first, with read_page):", *lines, "Europe PMC:"]
        try:
            papers = ctx.europe_pmc.search(query, page_size=int(max_results))
        except SourceError as exc:
            return "\n".join([*lines, f"ERROR: {exc}"])
        for p in papers:
            ctx.papers[p.id] = p
            copy = held(p)
            mark = f" | in the library: {document_record(copy).sha256}" if copy is not None else ""
            lines.append(f"id {p.id} | pmid {p.pmid or '-'} | pmcid {p.pmcid or '-'} | {p.year} | {p.journal} | "
                         f"{'open access' if p.open_access else 'not open access'} | {p.title}{mark}")
        return "\n".join(lines) or "no hits"

    def read_abstract(paper_id: str) -> str:
        paper = ctx.papers.get(paper_id)
        if paper is None:
            return "ERROR: search for the paper first (search_literature)"
        if (copy := held(paper)) is not None:
            return shown(copy, "ALREADY IN THE LIBRARY: ")
        if not paper.abstract:
            return "ERROR: no abstract available"
        text = f"{paper.title}\n{paper.authors}. {paper.journal} {paper.year}. doi {paper.doi}\n\n{paper.abstract}"
        doc = ctx.library.add_text(text, f"abstract-{paper_id}.md", role="paper", by=ctx.actor,
                                   note=f"paper:{paper_id} abstract from Europe PMC")
        return stored(doc, from_pmc(paper, "abstract")) or f"doc_sha256 {document_record(doc).sha256} page 1\n{text}"

    def read_full_text(paper_id: str) -> str:
        paper = ctx.papers.get(paper_id)
        if paper is None:
            return "ERROR: search for the paper first (search_literature)"
        if (copy := held(paper, "full_text")) is not None:
            return shown(copy, "ALREADY IN THE LIBRARY: ")
        if not (paper.open_access and paper.pmcid):   # the owner's answer 13: agents store open-access papers only
            return "NOT OPEN ACCESS: only its abstract is kept (read_abstract); call request_full_text if the paper is needed"
        try:
            text = ctx.europe_pmc.full_text(paper.pmcid)
        except SourceError as exc:
            return f"ERROR: {exc}"
        doc = ctx.library.add_text(text, f"fulltext-{paper.pmcid}.md", role="paper", by=ctx.actor,
                                   note=f"paper:{paper_id} open-access full text from Europe PMC")
        return stored(doc, from_pmc(paper, "full_text")) or shown(doc, "")

    def read_page(doc_sha256: str, page: int) -> str:
        text = ctx.library.page_text(doc_sha256, int(page))
        return text if text is not None else "ERROR: no such document page"

    def search_documents(query: str, max_results: int = 8) -> str:
        hits = ctx.library.search(query, max(1, min(int(max_results), 20)))
        return "\n".join(f"{h.doc_sha256} p.{h.page} {h.title}: {h.snippet}" for h in hits) or "no matches"

    def request_full_text(title: str, authors: str, needed_for: str, doi: str = "", journal: str = "", year: int = 0) -> str:
        request_id, created = request_access(ctx.ws, title=title, authors=authors, doi=doi or None, journal=journal or None,
                                             year=year or None, needed_for=needed_for, by=ctx.actor)
        if created:
            ctx.access_requests.append(request_id)
        return f"{'RECORDED' if created else 'ALREADY REQUESTED'} {request_id}; continue with other sources"

    def mark_not_found(req_id: str, searched: str) -> str:
        ctx.not_found[req_id] = searched
        return f"NOTED: {req_id} not found"

    def store_page(result: dict[str, str]) -> str:
        """A web search result page, stored as a document so a quote from it is checked verbatim."""
        text = f"{result['title']}\n{result['url']}\n\n{result['content']}"
        name = "web-" + "".join(ch if ch.isalnum() else "-" for ch in result["url"].split("//", 1)[-1])[:80] + ".md"
        doc = ctx.library.add_text(text, name, role="retrieved_record", by=ctx.actor, note=f"web:{result['url']} (web search)")
        stored(doc, Retrieval(source="web search", held="page", url=result["url"], by=ctx.actor,
                              at=datetime.now(UTC).isoformat()))
        return document_record(doc).sha256

    s = {"type": "string"}
    web = search_tool(store_page, transport=ctx.web_transport)
    return [*([web] if web is not None else []),
        Tool("list_requirements", "The data-plan items to find, with the conditions to record.",
             {"type": "object", "properties": {}}, list_requirements),
        Tool("search_literature", "This project's library first, then Europe PMC (PubMed, PMC): ids, years, journals, "
                                  "open-access status, and the papers the library already holds.",
             {"type": "object", "properties": {"query": s, "max_results": {"type": "integer"}}, "required": ["query"]},
             search_literature),
        Tool("read_abstract", "Store and return the abstract of a paper from the last searches.",
             {"type": "object", "properties": {"paper_id": s}, "required": ["paper_id"]}, read_abstract),
        Tool("read_full_text", "Store and return page 1 of an open-access paper's full text (tables as rows).",
             {"type": "object", "properties": {"paper_id": s}, "required": ["paper_id"]}, read_full_text),
        Tool("read_page", "Return one page of a stored document.",
             {"type": "object", "properties": {"doc_sha256": s, "page": {"type": "integer"}}, "required": ["doc_sha256", "page"]},
             read_page),
        Tool("search_documents", "Keyword search over the uploaded and stored documents.",
             {"type": "object", "properties": {"query": s, "max_results": {"type": "integer"}}, "required": ["query"]},
             search_documents),
        Tool("request_full_text", "Ask a person to supply a paper that is not open access.",
             {"type": "object", "properties": {"title": s, "authors": s, "needed_for": s, "doi": s, "journal": s,
                                               "year": {"type": "integer"}}, "required": ["title", "authors", "needed_for"]},
             request_full_text),
        Tool("mark_not_found", "Record that nothing usable was found for a requirement, and what was searched.",
             {"type": "object", "properties": {"req_id": s, "searched": s}, "required": ["req_id", "searched"]},
             mark_not_found),
    ]


def build_tools(ctx: ResearchContext) -> list[Tool]:
    """A2: the reading tools plus propose_value."""
    s = {"type": "string"}
    return [*reading_tools(ctx), Tool(
        "propose_value", "Propose one value for a requirement, with a verbatim quote from a page you read.",
        {"type": "object", "properties": {
            "req_id": s, "target": s, "value": s, "unit": s, "quote": s, "doc_sha256": s, "page": {"type": "integer"},
            "source_type": {"type": "string", "enum": [t.value for t in SourceType]}, "locator": s,
            "conditions": {"type": "object", "description": "e.g. {\"species\": \"human\", \"method\": \"equilibrium dialysis\"}"},
            "note": s},
         "required": ["req_id", "target", "value", "quote", "doc_sha256", "page", "source_type"]},
        lambda **kw: propose_value(ctx, **kw))]


@dataclass
class ResearchOutcome:
    status: str
    proposed: list[str]
    rejected: list[dict[str, Any]]
    not_found: dict[str, str]
    access_requests: list[str]
    summary: str
    usage: dict[str, int]
    error: str = ""
    failure: str = ""            # LLM_UNAVAILABLE's kind (`llm.failure_kind`), kept in the run's record (P21)


def unfinished(ctx: ResearchContext) -> list[RequirementItem]:
    """Inputs that are neither covered nor marked not found, and got no proposal in this run."""
    from modeler_project.evidence_register import items

    mine = [r for r in ctx.requirements if r.kind in ("parameter", "formulation", "system")]
    status = statuses(mine, items(ctx.ws))
    proposed = {e.req_id for e in items(ctx.ws) if e.id in set(ctx.proposed)}
    return [r for r in ordered(mine, status) if status[r.req_id].status in ("missing", "conflict", "weak")
            and r.req_id not in proposed and r.req_id not in ctx.not_found]


def run_research(model: ChatModel, ctx: ResearchContext, *, drug: str, max_turns: int = 120,
                 log_step: Callable[[dict[str, Any]], None] = lambda s: None) -> ResearchOutcome:
    """The search, told the project's context and each input's status; then, while turns remain, a second pass on the
    inputs the first left with neither a value nor a "not found", so that none is dropped silently."""
    from modeler_project.evidence_register import items

    facts = ctx.facts or ProjectFacts(drug=drug)
    mine = [r for r in ctx.requirements if r.kind in ("parameter", "formulation", "system")]
    first = max(1, (max_turns * 2) // 3)
    outcome = run_tool_loop(model, system=SYSTEM_PROMPT, user=task(facts, mine, statuses(mine, items(ctx.ws))),
                            tools=build_tools(ctx), max_turns=first, log_step=log_step)
    summary, usage = outcome.final_text, dict(outcome.usage)
    left = unfinished(ctx) if not outcome.error else []
    if left and max_turns - first > 0:
        again = run_tool_loop(model, system=SYSTEM_PROMPT, user=follow_up(left), tools=build_tools(ctx),
                              max_turns=max_turns - first, log_step=log_step)
        summary = f"{summary}\n\nSecond pass ({len(left)} inputs):\n{again.final_text}"
        usage = {k: usage.get(k, 0) + again.usage.get(k, 0) for k in {*usage, *again.usage}}
        outcome = again if again.error else outcome
    return ResearchOutcome(status=outcome.status, proposed=ctx.proposed, rejected=ctx.rejected, not_found=ctx.not_found,
                           access_requests=ctx.access_requests, summary=summary, usage=usage, error=outcome.error,
                           failure=outcome.failure)


# The search per input, side by side (plan 2026-11-05 §3.3: "search per input in parallel, cap turns per input"). What
# takes the time is the server model's turns (§1); the tools are quick, so they run one at a time across the searches.
WORKERS = 4                 # searches side by side (load and cost are looked at later: the owner, 2026-11-05 §5 q3)
TURNS_PER_INPUT = 12        # one input's own search, at most


def _one_at_a_time(tools: list[Tool], lock: threading.Lock) -> list[Tool]:
    """The tools, each call run alone across the parallel searches: they read and write the project's registers and
    library, which take one writer at a time."""
    def guard(handler: Callable[..., str]) -> Callable[..., str]:
        def run(**kwargs: Any) -> str:
            with lock:
                return handler(**kwargs)
        return run

    return [Tool(t.name, t.description, t.parameters, guard(t.handler)) for t in tools]


def run_research_per_input(model: ChatModel, ctx: ResearchContext, *, drug: str, max_turns: int = 120,
                           workers: int = WORKERS, turns_per_input: int = TURNS_PER_INPUT,
                           log_step: Callable[[dict[str, Any]], None] = lambda s: None) -> ResearchOutcome:
    """Each open input (missing, conflicting or weak) searched in its own conversation, `workers` at a time, each told
    the project and that one input, with its own cap of turns; an input already covered (by the structured sources, the
    client) is not searched again. The turns spent never exceed `max_turns`: the inputs beyond the budget wait for the
    next run, said so. Then, with the turns left, one pass on any input left with neither a value nor a "not found", so
    that none is dropped silently (as `run_research`)."""
    from modeler_project.evidence_register import items

    facts = ctx.facts or ProjectFacts(drug=drug)
    mine = [r for r in ctx.requirements if r.kind in ("parameter", "formulation", "system")]
    status = statuses(mine, items(ctx.ws))
    open_inputs = [r for r in ordered(mine, status) if status[r.req_id].status in ("missing", "conflict", "weak")]
    if not open_inputs:
        return ResearchOutcome(status="COMPLETED", proposed=ctx.proposed, rejected=ctx.rejected, not_found=ctx.not_found,
                               access_requests=ctx.access_requests, summary="Every input has a value: nothing to search.",
                               usage={"input_tokens": 0, "output_tokens": 0})
    per = max(3, min(turns_per_input, max_turns // len(open_inputs)))
    chosen = open_inputs[: max(1, max_turns // per)]
    tool_lock, log_lock = threading.Lock(), threading.Lock()
    tools = _one_at_a_time(build_tools(ctx), tool_lock)

    def logged(step: dict[str, Any]) -> None:
        with log_lock:
            log_step(step)

    def search(requirement: RequirementItem):
        return requirement, run_tool_loop(model, system=SYSTEM_PROMPT, user=one_input(facts, requirement, status[requirement.req_id]),
                                          tools=tools, max_turns=per, log_step=logged)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        done = list(pool.map(search, chosen))
    usage: dict[str, int] = {}
    for _r, o in done:
        for k, v in o.usage.items():
            usage[k] = usage.get(k, 0) + v
    lines = [f"{r.req_id}: {(o.final_text or o.error or o.status).strip()[:300]}" for r, o in done]
    if len(chosen) < len(open_inputs):
        lines.append(f"{len(open_inputs) - len(chosen)} more inputs wait for the next search (the turns of this one are spent): "
                     + ", ".join(r.req_id for r in open_inputs[len(chosen):]))
    errors = [o.error for _r, o in done if o.error]
    # the kind of the first search that failed (each input's own conversation), as the error said is the first's
    failure = next((o.failure for _r, o in done if o.error), "")
    left = [r for r in unfinished(ctx) if r in chosen] if not errors else []
    remaining = max_turns - sum(o.turns for _r, o in done)
    final = done[-1][1]
    if left and remaining > 0:
        again = run_tool_loop(model, system=SYSTEM_PROMPT, user=follow_up(left), tools=tools, max_turns=remaining,
                              log_step=logged)
        lines.append(f"Second pass ({len(left)} inputs): {again.final_text.strip()[:600]}")
        usage = {k: usage.get(k, 0) + again.usage.get(k, 0) for k in {*usage, *again.usage}}
        final = again
    status_ = "COMPLETED" if not errors and final.status == "COMPLETED" else ("LLM_UNAVAILABLE" if any(
        o.status == "LLM_UNAVAILABLE" for _r, o in done) else "INCOMPLETE")
    return ResearchOutcome(status=status_, proposed=ctx.proposed, rejected=ctx.rejected, not_found=ctx.not_found,
                           access_requests=ctx.access_requests, summary="\n".join(lines), usage=usage,
                           error=errors[0] if errors else "", failure=failure)
