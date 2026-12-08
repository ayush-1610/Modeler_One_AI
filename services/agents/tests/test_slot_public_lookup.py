"""Public lookups for the verifier (T38; plan 2026-12-05 slot-first Data room, decisions 4 and 5): per Compound/ADME slot
an agent reads the web search, Europe PMC and the public cache freely and returns `PublicValue`s in a fixed shape (value,
unit, conditions, source with DOI or URL, the quote it read); code drops a value with no checkable source and a model
outage gives "lookup unavailable", never a value. The model and the search answers are scripted; nothing is fetched
except in the live smoke test, which is skipped without a key. The page texts are test fixtures, not sources."""

from __future__ import annotations

import json
import os
from typing import Any

import pytest

from modeler_agents.llm import ChatResult, LLMUnavailableError, ToolCall
from modeler_agents.slots import public_lookup, verify
from modeler_agents.slots.compound import SlotCandidate
from modeler_agents.sources import Paper
from pbpk_domain import slots as slot_catalog

pytestmark = pytest.mark.req("T-47")

LOGP_PAGE = {"title": "Metformin | C4H11N5 - PubChem", "url": "https://pubchem.ncbi.nlm.nih.gov/compound/Metformin",
             "content": "Experimental Properties. LogP: log Kow = -2.64 (Hansch C et al. 1995). Solubility: freely "
                        "soluble in water."}
PKA_PAPER = Paper(id="1", source="MED", pmid="1", pmcid=None, doi="10.1000/example.pka", title="Metformin ionisation",
                  authors="A. Author", journal="J Test", year=2001, open_access=False,
                  abstract="Metformin is a strong base: its pKa is 12.4, so it is protonated at physiological pH.")


class Scripted:
    """Calls the tools in its script, one call per turn, then answers DONE."""

    provider, model = "scripted", "v1"

    def __init__(self, calls: list[tuple[str, dict[str, Any]]]):
        self.calls = list(calls)
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        if messages[-1]["role"] == "tool":
            self.seen.append(messages[-1]["content"])
        if not self.calls:
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        name, args = self.calls.pop(0)
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.seen)}", name=name, arguments=args,
                                                           raw_arguments=json.dumps(args)),),
                          finish_reason="tool_calls", usage={}, model=self.model)


class Down:
    provider, model = "down", "v1"

    def complete(self, messages, tools):
        raise LLMUnavailableError("connection refused", kind="connect")


class Literature:
    def __init__(self, papers: list[Paper]):
        self.papers = papers

    def search(self, query: str, *, page_size: int = 10) -> list[Paper]:
        return self.papers

    def full_text(self, pmcid: str) -> str:
        raise AssertionError("not open access")


def _web(pages: list[dict[str, str]]):
    def search(query: str) -> list[dict[str, str]]:
        return pages
    return search


def _slot(slot_id: str):
    return slot_catalog.get(slot_id)


def _submit(*values: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    return ("submit_public_values", {"values": list(values)})


LOGP = {"value": -2.64, "unit": "", "page_id": "w1", "quote": "LogP: log Kow = -2.64", "species": "",
        "reason": "PubChem's experimental properties state log Kow"}
PKA = {"value": 12.4, "unit": "", "page_id": "p1", "quote": "its pKa is 12.4", "pka_type": "base",
       "reason": "the abstract states the pKa of a strong base"}


def _lookup(calls, *, web=None, literature=None, root=None):
    model = Scripted(calls)
    return public_lookup.public_lookup(model, web=web, literature=literature, cache_root=root), model


def test_metformin_logp_and_pka_come_back_sourced_and_verify_compares_them(tmp_path):
    calls = {"compound.lipophilicity": [("web_search", {"query": "metformin logP"}), _submit(LOGP)],
             "compound.pka": [("literature_search", {"query": "metformin pKa"}), _submit(PKA)]}
    got: dict[str, list[verify.PublicValue]] = {}
    for slot_id, script in calls.items():
        lookup, _ = _lookup(script, web=_web([LOGP_PAGE]), literature=Literature([PKA_PAPER]), root=tmp_path)
        got[slot_id] = list(lookup(_slot(slot_id), "metformin"))

    (logp,) = got["compound.lipophilicity"]
    assert logp.value == -2.64 and logp.url == LOGP_PAGE["url"] and "log Kow = -2.64" in logp.quote
    (pka,) = got["compound.pka"]
    assert pka.value == 12.4 and pka.doi == "10.1000/example.pka" and pka.url.startswith("https://doi.org/10.1000/")
    assert pka.conditions.get("pka_type") == "base" and pka.quote == "its pKa is 12.4"

    table = {k: v for k, v in got.items()}
    cands = [SlotCandidate(slot_id="compound.lipophilicity", value=-1.43, unit="", quote="log P -1.43", file="d.md",
                           reason="delivery"),
             SlotCandidate(slot_id="compound.pka", value=12.4, unit="", quote="pKa 12.4", file="d.md", reason="delivery")]
    v_logp, v_pka = verify.verify(cands, "metformin", lambda slot, compound: table.get(slot.id, []))
    assert v_logp.outcome == "differs" and "-2.64" in v_logp.reason
    assert v_pka.outcome == "matched" and v_pka.public[0].doi == "10.1000/example.pka"


def test_a_quote_with_no_source_is_dropped(tmp_path):
    no_url = {"title": "a forum post", "url": "", "content": "LogP: log Kow = -2.64 I think"}
    bad = [dict(LOGP, page_id="w1"),                                   # the page has no URL nor DOI
           dict(LOGP, page_id="w9"),                                   # no such page
           dict(LOGP, page_id="w2", quote="LogP: log Kow = -1.00"),    # the quote is not on the page
           dict(LOGP, page_id="w2", value=-1.0)]                       # the value is not in the quote
    lookup, model = _lookup([("web_search", {"query": "metformin logP"}), _submit(*bad)],
                            web=_web([no_url, LOGP_PAGE]), root=tmp_path)
    assert lookup(_slot("compound.lipophilicity"), "metformin") == []
    answer = model.seen[-1]
    assert "no URL or DOI" in answer and "no page w9" in answer and "not on page w2" in answer
    assert "not in its quote" in answer


def test_a_pka_without_its_type_and_a_solubility_without_its_ph_are_dropped(tmp_path):
    page = {"title": "Metformin label", "url": "https://example.org/label", "content": "The pKa is 12.4 at 25 C. Solubility 300 mg/mL at 25 C."}
    pka, model = _lookup([("web_search", {"query": "q"}), _submit(dict(PKA, page_id="w1", quote="The pKa is 12.4",
                                                                       pka_type=""))], web=_web([page]), root=tmp_path)
    assert pka(_slot("compound.pka"), "metformin") == [] and "acid or base" in model.seen[-1]
    sol, model = _lookup([("web_search", {"query": "q"}),
                          _submit({"value": 300, "unit": "mg/mL", "page_id": "w1", "quote": "Solubility 300 mg/mL",
                                   "reason": "label"})], web=_web([page]), root=tmp_path / "s")
    assert sol(_slot("compound.solubility"), "metformin") == [] and "pH" in model.seen[-1]


def test_a_unit_code_cannot_convert_is_dropped_never_invented(tmp_path):
    page = {"title": "Metformin label", "url": "https://example.org/fu", "content": "Plasma protein binding is 12 furlongs."}
    lookup, model = _lookup([("web_search", {"query": "q"}),
                             _submit({"value": 12, "unit": "furlongs", "page_id": "w1", "species": "human", "share": "bound",
                                      "quote": "Plasma protein binding is 12 furlongs", "reason": "t"})],
                            web=_web([page]), root=tmp_path)
    assert lookup(_slot("compound.fraction_unbound"), "metformin") == []
    assert "unit cannot be converted" in model.seen[-1]


def _one(slot_id: str, page: dict[str, str], *answers: dict[str, Any], root):
    lookup, model = _lookup([("web_search", {"query": "q"}), _submit(*answers)], web=_web([page]), root=root)
    return list(lookup(_slot(slot_id), "metformin")), model.seen[-1]


def test_a_percentage_bound_becomes_the_unbound_fraction_and_a_rat_value_is_not_compared(tmp_path):
    page = {"title": "Metformin review", "url": "https://example.org/pb",
            "content": "Metformin is negligibly bound to plasma proteins: about 10% bound in humans. In rats 5% bound."}
    human = {"value": 10, "unit": "%", "page_id": "w1", "quote": "about 10% bound in humans", "species": "human",
             "share": "bound", "reason": "review"}
    rat = {"value": 5, "unit": "%", "page_id": "w1", "quote": "In rats 5% bound", "species": "rat", "share": "bound",
           "reason": "review"}
    got, _ = _one("compound.fraction_unbound", page, human, rat, root=tmp_path)
    assert [(p.unit, p.conditions["share"]) for p in got] == [("% bound", "bound"), ("% bound", "bound")]
    cand = SlotCandidate(slot_id="compound.fraction_unbound", value=0.9, unit="", quote="fu 0.9", file="d.md", reason="d")
    (v,) = verify.verify([cand], "metformin", lambda slot, compound: got)
    assert v.outcome == "matched" and v.public[0].stored == pytest.approx(0.9)
    assert v.public[1].within is None and "rat" in v.public[1].flags[0]
    no_share, said = _one("compound.fraction_unbound", page, dict(human, share=""), root=tmp_path / "b")
    assert no_share == [] and "bound or the unbound" in said


def test_a_superscript_exponent_in_an_abstract_is_kept(tmp_path):
    paper = Paper(id="2", source="MED", pmid="2", pmcid=None, doi="10.1000/example.peff", title="Metformin permeability",
                  authors="B. Author", journal="J Test", year=2002, open_access=False,
                  abstract="For metformin the specific intestinal permeability was 1.2 x 10<sup>-6</sup> cm/min.")
    answer = {"value": 1.2, "unit": "cm/min", "page_id": "p1", "quote": "permeability was 1.2 x 10^-6 cm/min",
              "reason": "the abstract"}
    lookup, model = _lookup([("literature_search", {"query": "q"}), _submit(answer)], literature=Literature([paper]),
                            root=tmp_path)
    assert lookup(_slot("compound.intestinal_permeability"), "metformin") == []
    assert "lost its exponent" in model.seen[-1]


def test_a_test_condition_and_another_drugs_value_are_dropped(tmp_path):
    page = {"title": "Antidiabetic drugs", "url": "https://example.org/r",
            "content": "Metformin is used first. Glibenclamide has log P 4.8 in octanol. Solubility 300 mg/mL at 25 C."}
    other = {"value": 4.8, "unit": "", "page_id": "w1", "quote": "Glibenclamide has log P 4.8", "reason": "r"}
    got, said = _one("compound.lipophilicity", page, other, root=tmp_path)
    assert got == [] and "may be another drug's" in said
    page = dict(page, title="Metformin hydrochloride")
    temp = {"value": 25, "unit": "mg/mL", "ph": 7, "page_id": "w1", "quote": "Solubility 300 mg/mL at 25 C",
            "reason": "r"}
    got, said = _one("compound.solubility", page, temp, root=tmp_path / "t")
    assert got == [] and "test condition" in said


def test_a_differing_public_value_says_its_conditions():
    cand = SlotCandidate(slot_id="compound.lipophilicity", value=1.0, unit="", quote="log P 1.0", file="d.md", reason="d")
    logd = verify.PublicValue(value=-1.2, unit="", source="Paper A", url="https://doi.org/10.1/a", quote="log D -1.2",
                              conditions={"ph": "7.4"})
    (v,) = verify.verify([cand], "metformin", lambda slot, compound: [logd])
    assert v.outcome == "differs" and any("pH 7.4" in f for f in v.flags)


def test_a_model_outage_is_lookup_unavailable_never_a_value(tmp_path):
    lookup = public_lookup.public_lookup(Down(), web=_web([LOGP_PAGE]), cache_root=tmp_path)
    with pytest.raises(public_lookup.LookupUnavailable, match="lookup unavailable"):
        lookup(_slot("compound.lipophilicity"), "metformin")
    cand = SlotCandidate(slot_id="compound.lipophilicity", value=-1.43, unit="", quote="log P -1.43", file="d.md",
                         reason="delivery")
    (v,) = verify.verify([cand], "metformin", lookup)
    assert v.outcome == "unavailable" and v.reason.startswith("lookup unavailable") and not v.public


def test_no_model_configured_is_unavailable_too(tmp_path):
    with pytest.raises(public_lookup.LookupUnavailable):
        public_lookup.public_lookup(None, cache_root=tmp_path)(_slot("compound.pka"), "metformin")


def test_results_are_cached_and_an_outage_is_not(tmp_path):
    script = [("web_search", {"query": "metformin logP"}), _submit(LOGP)]
    first, _ = _lookup(script, web=_web([LOGP_PAGE]), root=tmp_path)
    assert len(first(_slot("compound.lipophilicity"), "metformin")) == 1
    kept = sorted((tmp_path / "public_lookup").rglob("*.json.gz"))
    assert len(kept) == 1
    again = public_lookup.public_lookup(Down(), web=_web([]), cache_root=tmp_path)
    (cached,) = again(_slot("compound.lipophilicity"), "Metformin")
    assert cached.value == -2.64 and cached.url == LOGP_PAGE["url"]
    with pytest.raises(public_lookup.LookupUnavailable):
        again(_slot("compound.pka"), "metformin")
    assert sorted((tmp_path / "public_lookup").rglob("*.json.gz")) == kept


def test_slots_without_a_public_value_are_not_looked_up(tmp_path):
    lookup, model = _lookup([], root=tmp_path)
    assert lookup(_slot("compound.molecular_weight"), "metformin") == []        # PubChem's, not this agent's
    assert lookup(_slot("compound.partition_method"), "metformin") == []        # a modelling choice
    assert model.seen == []


def test_combined_lookup_takes_pubchem_for_mw_and_the_agent_for_the_rest(tmp_path):
    def pubchem(slot, compound):
        if slot.id != "compound.molecular_weight":
            return []
        return [verify.PublicValue(value=129.16, unit="g/mol", source="PubChem CID 4091",
                                   url="https://pubchem.ncbi.nlm.nih.gov/compound/4091", quote="129.16")]

    agent, _ = _lookup([("web_search", {"query": "q"}), _submit(LOGP)], web=_web([LOGP_PAGE]), root=tmp_path)
    both = verify.combined(pubchem, agent)
    assert [p.value for p in both(_slot("compound.molecular_weight"), "metformin")] == [129.16]
    assert [p.value for p in both(_slot("compound.lipophilicity"), "metformin")] == [-2.64]
    down = verify.combined(pubchem, public_lookup.public_lookup(Down(), cache_root=tmp_path / "d"))
    with pytest.raises(public_lookup.LookupUnavailable):
        down(_slot("compound.pka"), "metformin")


@pytest.mark.skipif(not (os.environ.get("MODELER_LLM_PROVIDER") and os.environ.get("OLLAMA_API_KEY")),
                    reason="live smoke test: needs a configured model (MODELER_LLM_PROVIDER) and OLLAMA_API_KEY")
def test_live_smoke_metformin_pka(tmp_path):
    from modeler_agents.llm import chat_model_from_env

    lookup = public_lookup.public_lookup(chat_model_from_env(), cache_root=tmp_path)
    found = lookup(_slot("compound.pka"), "metformin")
    assert all((p.url or p.doi) and p.quote for p in found)
