"""T-44: agent A2 on Europe PMC (mocked) — stored texts, verified quotes, access requests, graded evidence."""

from __future__ import annotations

import json

import httpx
import pytest

from modeler_agents.evidence_agent import ResearchContext, run_research
from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.sources import EuropePMC, jats_to_text
from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.brief import empty_brief
from modeler_project.documents import DocumentLibrary
from modeler_project.evidence_register import items
from modeler_project.requirements import derive, literature_items

pytestmark = pytest.mark.req("T-44")

JATS = """<article><front><article-meta><title-group><article-title>Pharmacokinetics of exampleamide</article-title>
</title-group><abstract><p>We measured plasma protein binding.</p></abstract></article-meta></front><body>
<sec><title>Results</title><p>The fraction unbound in human plasma was 9.1 % by equilibrium dialysis at 1 µM.</p>
<table-wrap><label>Table 2</label><caption><p>Physicochemical properties</p></caption><table>
<tr><th>Property</th><th>Value</th></tr><tr><td>logD7.4</td><td>2.1</td></tr></table></table-wrap></sec></body></article>"""

SEARCH = {"resultList": {"result": [
    {"id": "111", "source": "MED", "pmid": "111", "pmcid": "PMC9", "doi": "10.1/oa", "title": "Pharmacokinetics of exampleamide",
     "authorString": "Doe J, Roe R.", "journalInfo": {"journal": {"title": "Clin Pharmacokinet"}}, "pubYear": "2019",
     "isOpenAccess": "Y", "abstractText": "Exampleamide has an oral bioavailability of 78 %."},
    {"id": "222", "source": "MED", "pmid": "222", "pmcid": None, "doi": "10.1/closed", "title": "Closed paper",
     "authorString": "Smith A.", "journalInfo": {"journal": {"title": "J Pharm"}}, "pubYear": "2015", "isOpenAccess": "N"}]}}


def _transport(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/search"):
        return httpx.Response(200, json=SEARCH)
    if request.url.path.endswith("/PMC9/fullTextXML"):
        return httpx.Response(200, text=JATS)
    return httpx.Response(404)


def test_jats_tables_become_quotable_rows():
    text = jats_to_text(JATS)
    assert text.startswith("# Pharmacokinetics of exampleamide")
    assert "[Table 2] Physicochemical properties" in text and "logD7.4 | 2.1" in text


class Scripted:
    provider, model = "test", "scripted"

    def __init__(self, ctx):
        self.ctx = ctx
        self.turn = 0

    def complete(self, messages, tools):
        self.turn += 1
        calls = []
        if self.turn == 1:
            calls = [("list_requirements", {}), ("search_literature", {"query": "exampleamide protein binding"})]
        elif self.turn == 2:
            calls = [("read_full_text", {"paper_id": "111"}), ("read_full_text", {"paper_id": "222"})]
        elif self.turn == 3:
            sha = next(v.content["sha256"] for v in self.ctx.library.documents() if v.content["name"].startswith("fulltext"))
            calls = [
                ("propose_value", {"req_id": "REQ-bind.fu", "target": "bind.fu", "value": "9.1", "unit": "%",
                                   "quote": "fraction unbound in human plasma was 9.1 %", "doc_sha256": sha, "page": 1,
                                   "source_type": "PUBLICATION", "locator": "Results",
                                   "conditions": {"species": "human", "matrix": "plasma", "method": "equilibrium dialysis",
                                                  "drug concentration": "1 µM"}}),
                ("propose_value", {"req_id": "REQ-phys.logp", "target": "phys.logp", "value": "2.1", "quote": "logD7.4 | 2.1",
                                   "doc_sha256": sha, "page": 1, "source_type": "PUBLICATION", "locator": "Table 2",
                                   "conditions": {"type": "logD", "pH": "7.4"}}),
                ("propose_value", {"req_id": "REQ-bind.fu", "target": "bind.fu", "value": "0.2", "quote": "invented sentence here",
                                   "doc_sha256": sha, "page": 1, "source_type": "PUBLICATION"}),
                ("propose_value", {"req_id": "REQ-bind.fu", "target": "phys.logp", "value": "2", "quote": "x" * 20,
                                   "doc_sha256": sha, "page": 1, "source_type": "PUBLICATION"}),
                ("request_full_text", {"title": "Closed paper", "authors": "Smith A.", "needed_for": "solubility",
                                       "doi": "10.1/closed"}),
                ("mark_not_found", {"req_id": "REQ-phys.pka", "searched": "exampleamide pKa; europe pmc"}),
            ]
        return ChatResult(content="" if calls else "fu found; logD found; pKa not found", finish_reason="", model="s",
                          usage={"input_tokens": 1, "output_tokens": 1},
                          tool_calls=tuple(ToolCall(id=f"c{i}", name=n, arguments=a) for i, (n, a) in enumerate(calls)))


def test_a2_stores_what_it_reads_and_only_verified_values_enter_the_register(tmp_path):
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    ctx = ResearchContext(ws=ws, library=DocumentLibrary(ws), requirements=literature_items(derive(empty_brief("X", by="u"))),
                          actor="agent:ar_2", europe_pmc=EuropePMC(transport=httpx.MockTransport(_transport)))
    outcome = run_research(Scripted(ctx), ctx, drug="Exampleamide")
    assert outcome.status == "COMPLETED"
    assert {r["code"] for r in outcome.rejected} == {"INVALID_CITATION", "WRONG_TARGET"}
    evidence = {e.target: e for e in items(ws)}
    fu = evidence["bind.fu"]
    assert fu.value_pksim == pytest.approx(0.091) and fu.confidence == "A" and fu.source.doi == "10.1/oa"
    assert fu.source.title == "Pharmacokinetics of exampleamide" and fu.source.year == 2019
    assert evidence["phys.logp"].source.locator == "Table 2"
    assert len(ws.list(ArtifactKind.ACCESS_REQUEST)) == 1 and outcome.not_found == {"REQ-phys.pka": "exampleamide pKa; europe pmc"}
    # the inputs the run left with neither a value nor a "not found" get a second pass (the owner, 2026-11-03)
    assert json.loads(json.dumps(outcome.usage))["input_tokens"] == 5 and "Second pass" in outcome.summary


def test_the_library_comes_first_and_what_an_agent_stores_says_where_it_came_from(tmp_path):
    # the document library, PR 3 (the owner's answers 10 and 13): the library is read before anything is fetched again,
    # only an open-access full text is stored, and each stored text records its source and what of it is held
    from modeler_agents.evidence_agent import reading_tools

    fetched: list[str] = []

    def transport(request: httpx.Request) -> httpx.Response:
        fetched.append(request.url.path)
        return _transport(request)

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    europe_pmc = EuropePMC(transport=httpx.MockTransport(transport))

    def tools(library):
        ctx = ResearchContext(ws=ws, library=library, requirements=[], actor="agent:ar_2", europe_pmc=europe_pmc)
        return {t.name: t.handler for t in reading_tools(ctx)}

    first = tools(DocumentLibrary(ws, for_agents=True))
    assert "in the library" not in first["search_literature"](query="exampleamide")
    assert first["read_full_text"](paper_id="111").startswith("doc_sha256 ")
    assert first["read_full_text"](paper_id="222").startswith("NOT OPEN ACCESS: only its abstract is kept")
    library = DocumentLibrary(ws)
    (doc,) = library.documents()
    sha = doc.content["sha256"]
    retrieved = library.entry(sha).retrieved
    assert (retrieved.source, retrieved.held, retrieved.pmid, retrieved.doi, retrieved.url, retrieved.by) == (
        "Europe PMC", "full_text", "111", "10.1/oa", "https://doi.org/10.1/oa", "agent:ar_2")

    # a later run: the library's match comes first, the paper is marked as held and read from the library
    again = tools(DocumentLibrary(ws, for_agents=True))
    listing = again["search_literature"](query="fraction unbound plasma")
    assert listing.startswith("In this project's library") and f"in the library: {sha}" in listing
    assert again["read_full_text"](paper_id="111").startswith(f"ALREADY IN THE LIBRARY: doc_sha256 {sha}")
    assert again["read_abstract"](paper_id="111").startswith("ALREADY IN THE LIBRARY:")
    assert sum(p.endswith("/PMC9/fullTextXML") for p in fetched) == 1           # fetched once, then read from the library

    # withdrawn by a person: not found in the library, and fetching the same text again does not bring it back
    library.withdraw(sha, by="u1", reason="the wrong salt form")
    later = tools(DocumentLibrary(ws, for_agents=True))
    assert "in the library" not in later["search_literature"](query="exampleamide")
    assert later["read_full_text"](paper_id="111").startswith("WITHDRAWN: a person withdrew this document")
    assert library.entry(sha).withdrawn is not None



def test_a2_is_told_the_projects_context_and_works_on_the_missing_inputs_first(tmp_path):
    # the owner, 2026-11-03: the compound's parameters fetched in the project's context, every input found or marked
    from modeler_agents.research_brief import ProjectFacts, ordered, statuses, task
    from modeler_project.evidence import EvidenceItem, SourceRef, SourceType, new_id
    from modeler_project.evidence_register import propose

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    requirements = literature_items(derive(empty_brief("X", by="u")))
    propose(ws, EvidenceItem(id=new_id(), req_id="REQ-phys.logp", target="phys.logp", value=2.1, unit=None,
                             source_type=SourceType.REGULATORY_REVIEW, quote="logP 2.1", source=SourceRef(doi="10.1/r")),
            actor="u")
    propose(ws, EvidenceItem(id=new_id(), req_id="REQ-bind.fu", target="bind.fu", value=0.3, unit=None,
                             source_type=SourceType.PREDICTED, quote="fu 0.3 (predicted)", source=SourceRef(url="https://x")),
            actor="u")
    status = statuses(requirements, items(ws))
    assert status["REQ-phys.logp"].status == "covered" and status["REQ-bind.fu"].status == "weak"
    order = [r.req_id for r in ordered(requirements, status)]
    assert order.index("REQ-phys.pka") < order.index("REQ-bind.fu") < order.index("REQ-phys.logp")   # missing first

    seen: list[str] = []

    class Listing:
        provider, model = "test", "s"
        turn = 0

        def complete(self, messages, tools):
            self.turn += 1
            seen.extend(str(m.get("content", "")) for m in messages)
            calls = [("list_requirements", {})] if self.turn == 1 else []
            return ChatResult(content="done", finish_reason="", model="s", usage={"input_tokens": 1, "output_tokens": 1},
                              tool_calls=tuple(ToolCall(id=f"c{i}", name=n, arguments=a) for i, (n, a) in enumerate(calls)))

    facts = ProjectFacts(drug="Exampleamide", names=("EXA-101",), routes=("oral",), products=("EXA 10 mg tablet",),
                         populations=("healthy adults",), pathways=("CYP3A4",))
    ctx = ResearchContext(ws=ws, library=DocumentLibrary(ws), requirements=requirements, actor="agent:ar_3",
                          europe_pmc=EuropePMC(transport=httpx.MockTransport(_transport)), facts=facts)
    outcome = run_research(Listing(), ctx, drug="Exampleamide")
    opening = task(facts, requirements, status)
    assert "also: EXA-101" in opening and "Routes: oral" in opening and "Pathways the proposal names: CYP3A4" in opening
    assert "clinical pharmacology biopharmaceutics review" in opening and "do not stop while one is left" in opening
    listed = json.loads(next(s for s in seen if s.startswith("[{")))
    first = listed[0]
    assert first["status"] == "missing" and first["search_hints"] and first["what_to_do"] == "no value yet: find one"
    assert next(r for r in listed if r["req_id"] == "REQ-bind.fu")["known"][0].startswith("bind.fu = 0.3")
    assert "Second pass" in outcome.summary and any("still have neither a proposed value" in s for s in seen)


def test_a2_searches_each_open_input_in_its_own_conversation_side_by_side(tmp_path):
    """Plan 2026-11-05 §3.3: a search per input, in parallel, with a cap of turns per input; the turns spent never exceed
    the run's budget, and the inputs beyond it are said to wait for the next search."""
    import re
    import threading

    from modeler_agents.evidence_agent import run_research_per_input

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    requirements = [r for r in literature_items(derive(empty_brief("X", by="u"))) if r.kind == "parameter"]
    ctx = ResearchContext(ws=ws, library=DocumentLibrary(ws), requirements=requirements, actor="agent:ar_9",
                          europe_pmc=EuropePMC(transport=httpx.MockTransport(_transport)))
    two_at_once = threading.Barrier(2, timeout=10)      # opens only when two searches are in flight together
    seen: list[str] = []

    class PerInput:
        provider, model = "test", "per-input"

        def complete(self, messages, tools):
            req = re.search(r"one input only: (\S+)", messages[1]["content"]).group(1)
            if any(m.get("role") == "tool" for m in messages):
                return ChatResult(content=f"{req}: not found", finish_reason="", model="s", usage={"input_tokens": 1},
                                  tool_calls=())
            seen.append(req)
            if len(seen) <= 2:
                two_at_once.wait()
            return ChatResult(content="", finish_reason="", model="s", usage={"input_tokens": 1}, tool_calls=(
                ToolCall(id="1", name="mark_not_found", arguments={"req_id": req, "searched": f"{req}: europe pmc"}),))

    budget = 2 * 3 * 3                                    # three inputs' worth of turns at the floor of 3 turns each
    outcome = run_research_per_input(PerInput(), ctx, drug="Exampleamide", max_turns=budget, workers=4)
    assert len(requirements) > 3 and len(seen) == len(set(seen)) == budget // 3     # one conversation per input, within budget
    assert set(outcome.not_found) == set(seen) and outcome.status == "COMPLETED"
    assert "more inputs wait for the next search" in outcome.summary


class KeyRefused:
    """A model whose provider refuses its key, as the Claude client raises it (`kind="key"`)."""

    provider, model = "anthropic", "claude-sonnet-5-5"

    def complete(self, messages, tools):
        from modeler_agents.run import LLMUnavailableError

        raise LLMUnavailableError("The Claude API refused the key (401): check the key in the admin console (Keys)",
                                  kind="key")


def test_a_search_stopped_by_a_refused_key_says_its_failures_kind_for_the_run_record(tmp_path):
    """P21 (the audit's LLM-03): the tool loop knew the failure's kind, but A2's and A3's outcome kept only its words, so
    a page had to guess from them. The outcome carries the kind (`failure`), which the run's record keeps."""
    from modeler_agents.evidence_agent import run_research_per_input
    from modeler_agents.observed_data_agent import run_observed_data

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    requirements = literature_items(derive(empty_brief("X", by="u")))
    ctx = ResearchContext(ws=ws, library=DocumentLibrary(ws), requirements=requirements, actor="agent:ar_10",
                          europe_pmc=EuropePMC(transport=httpx.MockTransport(_transport)))
    for run in (run_research, run_research_per_input, run_observed_data):
        outcome = run(KeyRefused(), ctx, drug="Exampleamide", max_turns=6)
        assert (outcome.status, outcome.failure) == ("LLM_UNAVAILABLE", "key") and "refused the key" in outcome.error, run
