"""Public lookups for the verifier (T38; plan 2026-12-05 slot-first Data room, decisions 4 and 5): the second source for
each Compound/ADME slot that a public source states.

Per slot (logP, pKa with its type, solubility with its pH, fraction unbound, intestinal permeability) a model reads
freely: the web search (`web_search`, each result page kept), Europe PMC's literature search and open-access full texts
(`sources.EuropePMC`), both through the platform's public cache (`public_cache`). It answers through one submit tool in a
fixed shape, and code checks every value before it becomes a `verify.PublicValue` (decision 4: the agents read freely,
the output is fixed and checked):
- its page was read in this lookup and has a URL or a DOI (a value with no checkable source is dropped);
- the compound is named in the page's title, the quote or the quote's sentence; the quote is on the page word for word,
  and the value is in the quote, its exponent kept and not a test condition (`misread`); one value stated twice is one;
- its unit is one code converts to the slot's storage unit (`pbpk_domain.parameter_units`, the harvested units; a unit
  code does not know is dropped, never guessed);
- a pKa says its type (acid or base), a solubility the pH it was measured at, and a fraction unbound the species and
  whether the source states the bound or the unbound share (a "99 % bound" is fu 0.01: code converts it).
The problems go back to the model; what passes is returned with its conditions (pH, salt or base, species, pKa type),
its source, its URL or DOI and its quote. `verify.verify` then compares it with the candidate.

A completed lookup is kept in the public cache's folder (`<cache root>/public_lookup`, by the sha256 of the prompt
version, the slot and the compound's name; no name in plain text): a month for values, a day for "nothing found". A
model outage (or no model configured) raises `verify.LookupUnavailable` ("lookup unavailable") and is never kept; no
value stands in for it. "Nothing found" is kept only when a search ran. The key holds the tools offered (with or without
the web search), so a lookup made without the web is not reused once it is configured. The caller gives the free base's
name (`verify`'s contract). A slot no public source states for this compound (a modelling choice, the molecular weight
that PubChem gives, a product-specific value) is not asked.

Not here: the blood-to-plasma ratio and renal clearance or fraction excreted have no slot in the catalog (the
catalog is SME content, locked), so they are not looked up.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_agents.llm import ChatModel, Tool, run_tool_loop
from modeler_agents.public_cache import CachedTransport
from modeler_agents.slots import misread
from modeler_agents.slots.verify import Lookup, LookupFailed, LookupUnavailable, PublicValue
from modeler_agents.sources import EuropePMC
from modeler_agents.web_search import search_key
from modeler_agents.web_search import web_search as searched
from modeler_intake.citations import quote_appears_in
from pbpk_domain.atomic_io import atomic_write_bytes
from pbpk_domain.parameter_units import ConversionError, to_storage_unit
from pbpk_domain.slots import Slot

PROMPT_VERSION = "public-lookup-1"
FOUND_TTL = timedelta(days=30)
NOTHING_TTL = timedelta(days=1)
PAGE_CHARS = 6000
MAX_TURNS = 12

# the slots a public source states for a compound, and what the agent looks for (the brief's list, as the catalog
# names it); the molecular weight is PubChem's (`verify.pubchem_lookup`)
TARGETS: dict[str, str] = {
    "compound.lipophilicity": "the measured octanol/water partition coefficient: log P (or log D, with its pH)",
    "compound.pka": "each pKa of the compound, with its type as the source states it: acid or base",
    "compound.solubility": "the aqueous solubility, with the pH it was measured at and whether it is the salt's or the "
                           "free base's",
    "compound.fraction_unbound": "the fraction unbound in human plasma (or the percentage bound to plasma proteins), "
                                 "with the species and whether the source states the bound or the unbound share",
    "compound.intestinal_permeability": "the specific intestinal (transcellular) permeability a PK-Sim model of the "
                                        "compound uses, as a PBPK paper reports it; a Caco-2 apparent permeability or a "
                                        "human effective jejunal permeability is a different quantity: not this slot",
}
# the condition a value of the slot means nothing without
REQUIRED = {"compound.pka": "pka_type", "compound.solubility": "ph", "compound.fraction_unbound": "share"}
# the stated share of a protein binding as the harvested unit code converts it (`parameter_units`: "% bound" → 1 − x)
_SHARE_UNITS = {("bound", "%"): "% bound", ("bound", ""): "fraction bound", ("unbound", "%"): "% unbound"}


class PublicAnswer(BaseModel):
    """One public value as the model submits it."""

    model_config = ConfigDict(extra="forbid")

    value: float = Field(allow_inf_nan=False, description="as written in the quote")
    unit: str = Field("", description="as the source writes it; empty for a log value or a pKa")
    page_id: str = Field(description="the page it is quoted from (w1, p1, ... as the searches list them)")
    quote: str = Field(description="the page's words that state the value, copied exactly")
    ph: float | None = Field(None, description="the pH the value was measured at, when the source states it")
    form: Literal["salt", "base", ""] = Field("", description="whose value: the salt's or the free base's, if stated")
    species: str = Field("", description="the species, when the value is a biological one (fraction unbound)")
    pka_type: Literal["acid", "base", ""] = Field("", description="pKa only: acid or base, as the source states it")
    share: Literal["bound", "unbound", ""] = Field("", description="protein binding only: whether the value is the "
                                                                   "bound share or the unbound (free) share")
    reason: str = Field("", description="plain English: why this value, from where")


class PublicAnswers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: list[PublicAnswer]


@dataclass
class _Page:
    title: str
    url: str
    text: str
    doi: str = ""
    source: str = ""
    pmcid: str = ""


def _plain(text: str) -> str:
    """A text with its HTML markup taken out, a superscript kept as a power ("10<sup>-6</sup>" → "10^-6")."""
    text = re.sub(r"<sup>\s*", "^", text, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", re.sub(r"<[^>]+>", "", text))


def _names(compound: str, page: _Page, quote: str) -> bool:
    """The compound is named in the page's title, in the quote or in the sentence the quote is in."""
    name = compound.strip().lower()
    if name in page.title.lower() or name in quote.lower():
        return True
    text, head = page.text.lower(), quote.strip().lower()[:40]
    at = text.find(head)
    while at >= 0:
        start = max(text.rfind(". ", 0, at), text.rfind("\n", 0, at)) + 1
        stops = [i for i in (text.find(". ", at + len(head)), text.find("\n", at + len(head))) if i >= 0]
        if name in text[start:min(stops) if stops else len(text)]:
            return True
        at = text.find(head, at + 1)
    return False


def _doi_of(url: str) -> str:
    m = re.search(r"doi\.org/(10\.\d{4,9}/\S+)", url)
    return m.group(1).rstrip(".") if m else ""


def _check(answer: PublicAnswer, slot: Slot, compound: str, pages: Mapping[str, _Page]) -> PublicValue | str:
    """The answer as a public value, or why it is dropped."""
    where = f"{answer.page_id} ({misread.shown(answer.value)})"
    page = pages.get(answer.page_id)
    if page is None:
        return f"{where}: no page {answer.page_id} was read in this lookup; search, then quote a page it lists"
    if not (page.url or page.doi):
        return f"{where}: the page has no URL or DOI, so the value cannot be checked: dropped"
    if not quote_appears_in(page.text, answer.quote):
        return f"{where}: the quote is not on page {answer.page_id}; copy its words exactly"
    if not _names(compound, page, answer.quote):
        return (f"{where}: neither the page's title, the quote nor its sentence names {compound}: the value may be "
                "another drug's")
    if why := misread.exponent_lost(answer.value, answer.quote):
        return f"{where}: {why}"
    if not misread.stated_in(answer.value, answer.quote):
        return f"{where}: the value is not in its quote"
    if why := misread.condition_read(answer.value, answer.unit, answer.quote, slot):
        return f"{where}: {why}"
    need = REQUIRED.get(slot.id)
    if need == "pka_type" and not answer.pka_type:
        return f"{where}: a pKa needs its type, acid or base, as the source states it; without it, leave it out"
    if need == "ph" and answer.ph is None:
        return f"{where}: a solubility needs the pH it was measured at, as the source states it; without it, leave it out"
    if need == "share" and not (answer.share and answer.species.strip()):
        return (f"{where}: a protein binding needs the species and whether the value is the bound or the unbound share, "
                "as the source states them; without them, leave it out")
    unit = answer.unit.strip()
    if need == "share":
        key = "%" if unit.replace(" ", "").lower() in ("%", "percent", "%bound", "%unbound", "%free") else unit
        unit = _SHARE_UNITS.get((answer.share, key), unit)
    try:
        to_storage_unit(slot.cpf_keys[0], answer.value, unit or None)
    except ConversionError as exc:
        return f"{where}: its unit cannot be converted by code ({exc}); give the unit as the source writes it"
    conditions = {k: v for k, v in (("ph", "" if answer.ph is None else f"{answer.ph:g}"), ("form", answer.form),
                                    ("species", answer.species.strip()), ("pka_type", answer.pka_type),
                                    ("share", answer.share)) if v}
    return PublicValue(value=answer.value, unit=unit, source=page.source or page.title or page.url,
                       url=page.url or f"https://doi.org/{page.doi}", doi=page.doi, quote=answer.quote.strip(),
                       conditions=conditions)


_SYSTEM = """You find a second, public source for one input of a PBPK model (PK-Sim) of a compound.
Search the web and the literature, read the pages, and submit once with submit_public_values each value a page states:
the value and unit as written, the page id, the page's words that state it (copied exactly), and the conditions the
source states (pH, salt or free base, species, the pKa's type). Prefer measured values from regulatory reviews, labels,
peer-reviewed papers and curated databases; a value a database predicted is not a measurement: leave it out. Never
compute, convert or average a value. Values from different sources are submitted separately. When no page states it,
submit an empty list."""


def _task(slot: Slot, compound: str) -> str:
    return (f"Compound: {compound}\nInput: {slot.label}" + (f" (stored in {slot.unit})" if slot.unit else "")
            + f"\nLook for: {TARGETS[slot.id]}")


class _Cache:
    def __init__(self, root: Path | None, now: Callable[[], datetime]):
        self.root, self.now = (Path(root) / "public_lookup" if root else None), now

    def _path(self, slot: Slot, compound: str, tools: str) -> Path | None:
        if self.root is None:
            return None
        key = hashlib.sha256(json.dumps([PROMPT_VERSION, slot.id, TARGETS[slot.id], tools, compound.strip().lower()]
                                        ).encode()).hexdigest()
        return self.root / key[:2] / f"{key}.json.gz"

    def get(self, slot: Slot, compound: str, tools: str) -> list[PublicValue] | None:
        path = self._path(slot, compound, tools)
        if path is None or not path.is_file():
            return None
        try:
            entry = json.loads(gzip.decompress(path.read_bytes()))
            values = [PublicValue.model_validate(v) for v in entry["values"]]
            age = self.now() - datetime.fromisoformat(entry["fetched_at"])
        except Exception:  # noqa: BLE001 - an entry that cannot be read is asked again
            return None
        return values if age <= (FOUND_TTL if values else NOTHING_TTL) else None

    def put(self, slot: Slot, compound: str, tools: str, values: list[PublicValue]) -> None:
        path = self._path(slot, compound, tools)
        if path is not None:
            entry = {"fetched_at": self.now().isoformat(timespec="seconds"),
                     "values": [v.model_dump(mode="json") for v in values]}
            try:
                atomic_write_bytes(path, gzip.compress(json.dumps(entry).encode()))
            except OSError:
                pass                      # a cache that cannot be written loses the reuse, never the values found


def public_lookup(model: ChatModel | None, *, web: Callable[[str], list[dict[str, str]]] | None = None,
                  literature: Any = None, cache_root: Path | None = None, env: Mapping[str, str] | None = None,
                  max_turns: int = MAX_TURNS, now: Callable[[], datetime] | None = None) -> Lookup:
    """A `verify.Lookup` for the Compound/ADME slots that public sources state. `web(query)` gives result pages
    ({title, url, content}; default: the web search when its key is set, else none) and `literature` searches papers
    (default: Europe PMC); both go through the public cache under `cache_root` when it is given."""
    cache = _Cache(cache_root, now or (lambda: datetime.now(UTC)))
    if web is None and search_key(env):
        transport = CachedTransport("web_search", cache_root) if cache_root else None

        def web(query: str) -> list[dict[str, str]]:
            return searched(query, 5, env=env, transport=transport)
    if literature is None:
        literature = EuropePMC(transport=CachedTransport("europe_pmc", cache_root) if cache_root else None)
    search = web

    def lookup(slot: Slot, compound: str) -> list[PublicValue]:
        if slot.id not in TARGETS:
            return []
        if not compound.strip():
            raise LookupFailed("no compound name to look up")
        offered = "web+literature" if search is not None else "literature"
        if (kept := cache.get(slot, compound, offered)) is not None:
            return kept
        if model is None:
            raise LookupUnavailable("lookup unavailable: no model is configured for the public lookup")
        pages: dict[str, _Page] = {}
        saved: list[PublicValue] = []
        string = {"type": "string"}

        def keep(prefix: str, page: _Page) -> str:
            pid = f"{prefix}{sum(1 for k in pages if k.startswith(prefix)) + 1}"
            pages[pid] = page
            return pid

        def web_search(query: str) -> str:
            try:
                results = search(query) if search else []
            except Exception as exc:  # noqa: BLE001 - the model is told and tries another source
                return f"ERROR: {exc}"
            rows = []
            for r in results:
                title, url, text = (str(r.get(k) or "") for k in ("title", "url", "content"))
                if text.strip():
                    pid = keep("w", _Page(title, url, text, _doi_of(url), title))
                    rows.append(f"{pid} | {title} | {url or 'no URL'} | {text[:300]}")
            return "\n".join(rows) or "no results"

        def literature_search(query: str) -> str:
            try:
                papers = literature.search(query, page_size=10)
            except Exception as exc:  # noqa: BLE001
                return f"ERROR: {exc}"
            rows = []
            for p in papers:
                url = f"https://doi.org/{p.doi}" if p.doi else (f"https://europepmc.org/article/{p.source}/{p.id}"
                                                                if p.source and p.id else "")
                cite = f"{p.authors} ({p.year or 'n.d.'}). {p.title}. {p.journal}".strip()
                pid = keep("p", _Page(_plain(p.title), url, _plain(f"{p.title}\n{p.abstract}"), p.doi or "", _plain(cite),
                                      p.pmcid if p.open_access and p.pmcid else ""))
                rows.append(f"{pid} | {pages[pid].source} | {url or 'no URL'}"
                            + (" | open access: read_full_text" if pages[pid].pmcid else "")
                            + f" | {_plain(p.abstract)[:300]}")
            return "\n".join(rows) or "no results"

        def read_page(page_id: str, start: int = 0) -> str:
            if page_id not in pages:
                return f"ERROR: no page {page_id}; the pages are {', '.join(pages) or 'none yet'}"
            text = pages[page_id].text
            start = max(0, int(start))
            more = f"\n(more from start={start + PAGE_CHARS})" if len(text) > start + PAGE_CHARS else ""
            return text[start:start + PAGE_CHARS] + more

        def read_full_text(page_id: str) -> str:
            page = pages.get(page_id)
            if page is None or not page.pmcid:
                return "ERROR: no open-access full text for that page"
            try:
                page.text = _plain(f"{page.title}\n{literature.full_text(page.pmcid)}")
            except Exception as exc:  # noqa: BLE001
                return f"ERROR: {exc}"
            return read_page(page_id)

        def submit(**arguments: Any) -> str:
            try:
                answers = PublicAnswers.model_validate(arguments)
            except ValueError as exc:
                return f"not saved: the answer does not fit the form: {str(exc)[:800]}"
            checked = [_check(a, slot, compound, pages) for a in answers.values]
            kept = {(c.value, c.unit, c.url, c.quote): c for c in checked if isinstance(c, PublicValue)}
            saved[:] = list(kept.values())
            dropped = [c for c in checked if isinstance(c, str)]
            if dropped:
                return (f"saved {len(saved)}; dropped (fix and submit all again, or leave them out):\n- "
                        + "\n- ".join(dropped[:20]))
            return f"saved {len(saved)}"

        query = {"type": "object", "properties": {"query": string}, "required": ["query"]}
        tools = [Tool("literature_search", "Search Europe PMC (papers: title, abstract, DOI). Each hit is a page p1, "
                      "p2, ...", query, literature_search),
                 Tool("read_page", f"Read a page ({PAGE_CHARS} characters from `start`).",
                      {"type": "object", "properties": {"page_id": string, "start": {"type": "integer"}},
                       "required": ["page_id"]}, read_page),
                 Tool("read_full_text", "Read an open-access paper's full text into its page.",
                      {"type": "object", "properties": {"page_id": string}, "required": ["page_id"]}, read_full_text),
                 Tool("submit_public_values", "Submit the values: {values: [{value, unit, page_id, quote, ph, form, "
                      "species, pka_type, reason}]}.", PublicAnswers.model_json_schema(), submit)]
        if search is not None:
            tools.insert(0, Tool("web_search", "Search the web for primary sources (labels, regulatory reviews, papers, "
                                 "databases). Each result is a page w1, w2, ...", query, web_search))
        outcome = run_tool_loop(model, system=_SYSTEM, user=_task(slot, compound), tools=tools, max_turns=max_turns,
                                on_restart=saved.clear)
        if outcome.status == "LLM_UNAVAILABLE":
            raise LookupUnavailable(f"lookup unavailable: the model could not answer ({outcome.error})"[:500])
        found = list(saved)
        if outcome.status == "COMPLETED" and (found or pages):
            cache.put(slot, compound, offered, found)
        return found

    return lookup


__all__ = ["PROMPT_VERSION", "TARGETS", "LookupUnavailable", "PublicAnswer", "PublicAnswers", "public_lookup"]
