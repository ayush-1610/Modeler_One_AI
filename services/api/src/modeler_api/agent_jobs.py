"""The API's one seam to the agents package (docs/ARCHITECTURE_BOUNDARIES.md, rule B4; `[seams]` in boundaries.toml).

Routers reach the LLM edge only through this module and never import `modeler_agents` themselves (bar two deterministic
helpers, the quote check and the recipe review, which leave the agents package in phase 5c), so replacing an agent or
the agents package touches this file, not the HTTP layer. What is here:
- the configured model (`chat_model`, `require_chat_model`, `agents_status`), and the providers asked about it: a key's
  test (`test_key`) and whether a provider serves an agent's exact model id (`check_model`, plan 2026-11-28-one-journey
  P21; one function, so phase 5's gateway can take it over as a unit);
- an agent run's record (`AgentRun`: started, each step logged, finished once) and the records a page lists;
- one entry point per agent: A1 proposal intake, A2/A3 literature research, A4 sheet triage, sheet reading, client
  documents, and the intake pipeline's table mapper and prose extractor, A5 planning, and the Data room's run (its
  reading by code, then A6-A10, each on the model the console set for it).

Each imports `modeler_agents` when called: the package brings the provider SDKs, which an API that runs with agents off
never needs to load.
"""

from __future__ import annotations

import logging
from collections.abc import Collection
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import HTTPException

from modeler_api import jobs, platform_settings
from modeler_api.config import get_settings

_log = logging.getLogger(__name__)

# --- the configured model ------------------------------------------------------------------------------------------


def _metered(model: Any, agent: str | None, read_root: str) -> Any:
    """`model` with each of its paid models (`platform_settings.PAID_PROVIDERS`) recording every call's cost on the
    month's paid ledger (`PaidSpend`), with no cap: the month's paid spend counts every agent's calls (A1 … A10), and
    the Data room's run moves its models behind its own capped budget (`dataroom_run`)."""
    from modeler_agents.spend import SpendBudget, guard_paid

    if not read_root:
        return model
    ledger = platform_settings.PaidSpend(read_root)
    return guard_paid(model, SpendBudget(run_cap=None, month_cap=None, record=ledger.record),
                      platform_settings.PAID_PROVIDERS, agent or "")


def chat_model(agent: str | None = None) -> tuple[Any | None, str | None]:
    """The chat model `agent` (A1 … A10) runs on, or None with the configuration error (None too when agents are off):
    the admin console's setting for it with its provider's active key (`platform_settings`), else the server's
    environment. Read at each start, so a change in the console needs no restart. Each paid model records its calls'
    cost on the month's paid ledger (`_metered`)."""
    from modeler_agents.llm import FallbackChat, LLMConfigError, chat_model_from_env

    settings = get_settings()
    try:
        env = platform_settings.model_env(settings.read_root, settings.master_key, agent) if agent else None
        model = chat_model_from_env(env)
    except (LLMConfigError, platform_settings.SettingsError) as exc:
        return None, str(exc)
    if model is None:
        return None, None              # off stays off: the chain is for a model that fails, not for one switched off
    # the models it goes on with when its own fails (the owner, 2026-11-22), each built from the console's keys
    chain = []
    for label, chain_env in platform_settings.chain_envs(settings.read_root, settings.master_key, agent):
        try:
            if (other := chat_model_from_env(chain_env)) is not None:
                chain.append((label, other))
        except LLMConfigError:
            continue
    if not chain:
        return _metered(model, agent, settings.read_root), None
    return _metered(FallbackChat([model, *(m for _l, m in chain)],
                                 labels=[f"{model.provider}/{model.model}", *(label for label, _m in chain)]),
                    agent, settings.read_root), None


def project_model(agent: str, ws: Any) -> tuple[Any | None, str | None]:
    """The model `agent` runs on for this project's client files (the governance review, 2026-11-22): its own model and
    the failover list, less every cloud service the project's company has no recorded permission for
    (`modeler_project.data_permissions`, kept by an administrator for the whole company). With none left the work
    stops, saying what to record."""
    from modeler_agents.llm import FallbackChat
    from modeler_project.data_permissions import DataPermissions, service_label

    model, problem = chat_model(agent)
    if model is None or ws is None:
        return model, problem
    permissions = DataPermissions.of(ws)
    models = list(getattr(model, "models", [model]))
    labels = list(getattr(model, "labels", [f"{getattr(model, 'provider', '')}/{getattr(model, 'model', '')}"]))
    kept = [(label, m) for label, m in zip(labels, models, strict=True) if permissions.allows(getattr(m, "provider", ""))]
    if not kept:
        refused = ", ".join(dict.fromkeys(service_label(getattr(m, "provider", "")) for m in models))
        return None, (f"this company's files may not be sent to {refused}: an administrator records the client's "
                      "permission for it (Admin → Companies → the company → Where its files may go), or sets the agent "
                      "to the in-house model")
    if len(kept) == len(models):
        return model, None
    if len(kept) == 1:
        return kept[0][1], None
    return FallbackChat([m for _l, m in kept], labels=[label for label, _m in kept]), None


def require_project_model(off: str, agent: str, ws: Any) -> Any:
    """`require_chat_model` for a project's client files: 409 with why when the project allows none of its models."""
    model, problem = project_model(agent, ws)
    if problem:
        raise HTTPException(status_code=409, detail=problem)
    if model is None:
        raise HTTPException(status_code=409, detail=off)
    return model


#: why the agents are off, as a project's pages say it (final review round 7: a hover title on Client files read "agents
#: are off (MODELER_LLM_PROVIDER not set)"); the setting's name and a configuration error go to the server's log and the
#: admin console, which name what to set
AGENTS_OFF = "no AI model is set up on this server"
AGENTS_MISCONFIGURED = "the AI model set up on this server cannot be used: the admin console says why"


def log_agents_status() -> None:
    """Say in the server's log, at its start, why the agents are off, by the setting to change (a project's pages say it
    in words, `agents_status`). Once per start: no state is kept between requests."""
    model, problem = chat_model()
    if problem:
        _log.warning("agents off: %s", problem)
    elif model is None:
        _log.info("agents off: MODELER_LLM_PROVIDER not set")


def agents_status(agent: str | None = None, *, admin: bool = False, ws: Any = None) -> dict[str, Any]:
    """Whether `agent` (or, without one, the server's environment) has a model, without exposing any key. A project's
    pages get why in words (`AGENTS_OFF`, `AGENTS_MISCONFIGURED`); the admin console (`admin`) gets the configuration's
    own words, which name the setting to change; the server's log says it at the start (`log_agents_status`). With a
    project's workspace (`ws`), only the models its files may be sent to count (`project_model`)."""
    model, problem = project_model(agent, ws) if ws is not None and agent else chat_model(agent)
    if problem:
        # a project's own refusal is said as it is (it names what to record); a configuration error in words
        said = problem if admin or "may not be sent" in problem else AGENTS_MISCONFIGURED
        return {"enabled": False, "problem": said}
    if model is None:
        settings = get_settings()
        setting = platform_settings.AgentSettings(settings.read_root).current(agent) if agent and settings.read_root else None
        if setting and setting["provider"] == "off":
            return {"enabled": False, "problem": f"off in the admin console ({setting['reason']})"}
        return {"enabled": False, "problem": "agents are off (MODELER_LLM_PROVIDER not set)" if admin else AGENTS_OFF}
    return {"enabled": True, "provider": model.provider, "model": model.model, "then": list(getattr(model, "labels", [])[1:])}


LISTED = ("litellm", "groq", "nvidia", "openai_compat")    # the OpenAI-compatible providers, which list their models
_NAMED = {"litellm": "The in-house proxy", "groq": "GroqCloud", "nvidia": "NVIDIA's API catalog",
          "openai_compat": "The service"}


def _listing(provider: str, fields: dict[str, str], model: str = "") -> tuple[str, Any]:
    """An OpenAI-compatible provider's GET /models with the key (no model is asked, so it costs nothing): its address
    and what it answered (`modeler_agents.llm.ModelListing`)."""
    from modeler_agents.llm import PROVIDERS, OpenAICompatChat

    base = (fields.get("base_url") or PROVIDERS[provider].base_url).strip()
    key = fields.get("key" if provider == "litellm" else "api_key") or ""
    chat = OpenAICompatChat(provider=provider, base_url=base, api_key=key, model=model, timeout_s=30, max_retries=0)
    return base, chat.listing()


def test_key(provider: str, fields: dict[str, str]) -> tuple[bool, str, list[str]]:
    """Whether a stored key answers, and the model ids it lists: the in-house proxy, GroqCloud, NVIDIA and any other
    OpenAI-compatible service list the models they serve with it, the Claude API those the key may use (no model is
    asked, so a test costs nothing); Bedrock lists none, and is sent one short message. The ids listed become that
    provider's pick list on the Models page (P21). The answer never holds the key: a provider that echoes the token it
    received has it replaced by its last 4 characters (`platform_settings.redacted`)."""
    ok, message, served = _test_key(provider, fields)
    return ok, platform_settings.redacted(message, provider, fields), served


def _test_key(provider: str, fields: dict[str, str]) -> tuple[bool, str, list[str]]:
    from modeler_agents.llm import PROVIDERS

    if provider in LISTED:
        base, listing = _listing(provider, fields)
        served = list(listing.ids)
        if listing.status in (401, 403):
            return False, f"{_NAMED[provider]} refused the key (HTTP {listing.status}: {listing.said})", []
        fixed = provider in ("groq", "nvidia")        # a fixed address: only the key can be wrong
        if not served:
            where = f"HTTP {listing.status}: {listing.said}" if listing.status else listing.said
            return False, (f"no list of models from {base} ({where}): check the key (and that the server may reach it)"
                           if fixed else f"no list of models from {base} ({where}): check the address and the key"), []
        if fixed:                                     # the key answers with a list holding the default model
            default = PROVIDERS[provider].model
            return (True, f"answers; serves {default}", served) if default in served \
                else (False, f"answers, but {default} is not among its {len(served)} models", served)
        if provider == "litellm":
            return True, f"answers; serves {', '.join(served)}", served
        return True, f"answers; serves {len(served)} models", served
    if provider == "bedrock":
        ok, message = _test_bedrock(fields)
        return ok, message, []
    if provider == "anthropic":
        from modeler_agents.claude import check_api_key

        return check_api_key(fields["api_key"])
    return False, f"{provider} keys cannot be tested yet", []


NOT_CHECKED = "not checked"


def check_model(provider: str, model: str, fields: dict[str, str]) -> tuple[bool | None, str]:
    """Whether `provider` serves the exact model id `model` with this key (its fields opened), in the provider's own
    words (plan 2026-11-28-one-journey P21; the audit's LLM-02: a misspelled id was saved, and every call then failed):
    - the Claude API: the Models API's answer for that id (free);
    - Amazon Bedrock: one minimal message to that id (no Models API there; a few tokens, not metered);
    - the in-house proxy, GroqCloud, NVIDIA and another OpenAI-compatible service: the id among the models GET /models
      lists (free).
    True: served; False: not served, which refuses a save; None: the provider could not be asked (its key refused, no
    answer, an error of its own), said "not checked: …", which never blocks a save. The provider's words go to the
    save's audit event and the Models page, so a key it echoes is replaced by its last 4 characters first (the review
    of P21: a gateway's 401 named the token it received)."""
    try:
        if provider == "anthropic":
            from modeler_agents.claude import check_model as ask_claude

            ok, said = ask_claude(fields["api_key"], model)
        elif provider == "bedrock":
            from modeler_agents.claude import check_bedrock_model

            ok, said = check_bedrock_model(model, region=fields["aws_region"], api_key=fields.get("api_key"),
                                           aws_access_key=fields.get("aws_access_key"),
                                           aws_secret_key=fields.get("aws_secret_key"))
        elif provider in LISTED:
            ok, said = _listed(provider, model, fields)
        else:
            ok, said = None, f"{provider} cannot be asked about a model"
    except Exception as exc:  # noqa: BLE001 - a check that cannot be made is said, and never stops a save
        ok, said = None, f"{type(exc).__name__}: {str(exc)[:200]}"
    said = platform_settings.redacted(said, provider, fields)[:300]
    return ok, (f"{NOT_CHECKED}: {said}" if ok is None and not said.startswith(NOT_CHECKED) else said)


def _listed(provider: str, model: str, fields: dict[str, str]) -> tuple[bool | None, str]:
    base, listing = _listing(provider, fields, model)
    named = _NAMED[provider]
    if listing.status in (401, 403):
        return None, f"{named} refused the key (HTTP {listing.status}: {listing.said})"
    if listing.status != 200 or not listing.ids:
        return None, f"no list of models from {base} ({f'HTTP {listing.status}: ' if listing.status else ''}{listing.said})"
    if model in listing.ids:
        return True, f"{named} serves {model} (one of the {len(listing.ids)} models it lists)"
    shown = ", ".join(listing.ids[:8]) + (", …" if len(listing.ids) > 8 else "")
    return False, f"{named} does not serve {model!r}: it lists {len(listing.ids)} models ({shown})"


def models_changed(*, providers: Collection[str] = (), models: Collection[tuple[str, str]] = ()) -> list[str]:
    """An administrator made a key active for `providers`, or changed agents' models (`models`: each (provider, model
    id), the old and the new): this process's rests that the change can fix end (`modeler_agents.llm.HEALTH.forgive`: a
    refused key, a model not served, an account's limit), so a run resumed by the change asks the model just fixed
    instead of skipping it. Every other rest stays: a model that did not answer is not waited on again by every new
    conversation because an unrelated setting changed (the review of P21). The rests are per process: another worker
    keeps its own until they end (phase 5's gateway keeps one for all). The models whose rests ended."""
    from modeler_agents.claude import model_for
    from modeler_agents.llm import HEALTH

    pairs = {(p, m) for p, m in models if p and m}
    pairs |= {(p, model_for(p, m)) for p, m in pairs}          # as the model is built: a Claude id in its provider's form
    return HEALTH.forgive(providers=set(providers), models=pairs)


def estimate_delivery_usd(models: dict[str, str]) -> float:
    """The estimated cost of one ten-file Data room delivery with each agent on the given model id
    (`modeler_agents.usage_report.estimate_delivery_usd`; the seam to the agents for the admin console's presets)."""
    from modeler_agents.usage_report import estimate_delivery_usd as estimate

    return estimate(models)


CLAUDE_MODELS = ("anthropic.claude-opus-5-5", "anthropic.claude-sonnet-5-5", "anthropic.claude-haiku-5-5")   # Bedrock's ids
CLAUDE_API_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")                     # the Claude API's
BEDROCK_TEST_MODEL = "anthropic.claude-haiku-5-5"     # the cheapest Claude: a key test costs a fraction of a cent


def _test_bedrock(fields: dict[str, str]) -> tuple[bool, str]:
    """One short message to Claude Haiku 5.5 with the key (Bedrock offers no list of models to ask instead)."""
    from modeler_agents.claude import CHECK_TIMEOUT_S, ClaudeBedrockChat
    from modeler_agents.run import LLMUnavailableError

    # one short attempt, as a model's check makes: a key's Test runs inside the admin's request
    chat = ClaudeBedrockChat(model=BEDROCK_TEST_MODEL, region=fields["aws_region"], api_key=fields.get("api_key"),
                             aws_access_key=fields.get("aws_access_key"), aws_secret_key=fields.get("aws_secret_key"),
                             max_tokens=256, timeout_s=CHECK_TIMEOUT_S, max_retries=0)
    try:
        result = chat.complete([{"role": "user", "content": "Reply with the single word: ready"}], [])
    except LLMUnavailableError as exc:
        return False, str(exc)
    return True, f"answers in {fields['aws_region']} ({result.model})"


# --- run records ---------------------------------------------------------------------------------------------------


class AgentRun:
    """One agent run's record (modeler_agents.run_store): started on creation, each step logged, finished once."""

    def __init__(self, root: str | Path, *, tenant_id: str, project_id: str, agent: str, model, max_turns: int):
        from modeler_agents.run_store import FileRunStore

        self._runs = FileRunStore(root, project_id=project_id)
        self.run_id = self._runs.start_run(tenant_id=tenant_id, agent=agent, provider=model.provider, model=model.model,
                                           campaign_id=None, budget={"max_turns": max_turns},
                                           started_by=jobs.started_by.get())
        self.actor = f"agent:{self.run_id}"
        self._seq = 0
        self._model = model.model
        self._spent = 0.0

    def log_step(self, step: dict[str, Any]) -> None:
        from modeler_agents.usage_report import spent_usd

        self._seq += 1
        if step.get("type") == "model_turn":    # what the call cost: a paid model's list price, 0 for a free one
            self._spent += spent_usd(str(step.get("model") or self._model), step.get("usage") or {})
        self._runs.record_step(run_id=self.run_id, seq=self._seq, kind=step.get("type", "step"), content=step,
                               usage=step.get("usage", {}))

    def finish(self, outcome, summary: dict[str, Any]) -> None:
        # everything the run sent: on Claude, the uncached input and the cache's writes and reads (each turn's split is
        # in the run's steps)
        u = outcome.usage
        sent = u["input_tokens"] + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)
        self._runs.finish_run(run_id=self.run_id, status=outcome.status, input_tokens=sent,
                              output_tokens=u["output_tokens"], cost_usd=round(self._spent, 6), summary=summary)


def recorded_usage(root: str | Path, since: datetime | None = None) -> list[dict[str, Any]]:
    """Every recorded run of every tenant, code-only runs and the Data room's (A6 to A10) included: its tokens, the
    share read from the prompt cache, the time its models took, what it actually cost (paid models at list price) and
    what it would cost on each Claude model with its conversations cached (`modeler_agents.usage_report`; the admin
    console; plan 2026-11-28, phase 0)."""
    from modeler_agents.usage_report import PRICES, cost, read_runs

    return [{"run_id": r.run_id, "tenant_id": r.tenant, "project_id": r.project, "agent": r.agent, "model": r.model,
             "status": r.status, "started_at": r.started_at.isoformat() if r.started_at else None,
             "started_by": r.started_by, "turns": len(r.turns), "input_tokens": r.input_tokens,
             "output_tokens": r.output_tokens, "cache_read_tokens": r.cache_read,
             "model_seconds": round(r.model_seconds, 1), "spent_usd": round(r.spent_usd, 6),
             "usd": {m: cost(r, m, cached=True) for m in PRICES}}
            for r in read_runs(Path(root), since, code_runs=True)]


def claude_prices() -> dict[str, dict[str, float]]:
    """USD per million tokens of each Claude model the usage is priced at: input, cache write, cache read, output."""
    from modeler_agents.usage_report import PRICES

    return {m: dict(zip(("input", "cache_write_5m", "cache_read", "output"), p, strict=True)) for m, p in PRICES.items()}


def project_runs(root: str | Path | None, tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    """A project's agent runs, newest first (none when the store has no file root)."""
    from modeler_agents.run_store import FileRunStore

    return FileRunStore(root).runs(tenant_id, project_id=project_id) if root else []


def run_record(root: str | Path, run_id: str) -> dict[str, Any]:
    """One run's record (KeyError when there is no such run)."""
    from modeler_agents.run_store import FileRunStore

    return FileRunStore(root).get(run_id)


def run_steps(root: str | Path, run_id: str) -> list[dict[str, Any]]:
    """One run's steps; read only after the caller has checked the run is the viewer's."""
    from modeler_agents.run_store import FileRunStore

    return FileRunStore(root).steps(run_id)


# --- the agents ----------------------------------------------------------------------------------------------------


def proposal_intake(model, *, library, brief, actor: str, context_note: str, max_turns: int, log_step, before_risk=None):
    """A1: read the proposal documents into the brief (the outcome carries the brief it produced). `before_risk`: code's
    reading of what A1 left empty, applied before A1 drafts the ICH M15 ratings."""
    from modeler_agents.proposal_intake import IntakeContext, run_proposal_intake
    from modeler_project.dataroom.answer_cache import AnswerCache

    ctx = IntakeContext(library=library, brief=brief, actor=actor)
    # the tenant's answer cache (phase 3, never redo): the same documents read the same way are not read again
    ws = getattr(library, "ws", None)
    return run_proposal_intake(model, ctx, context_note=context_note, max_turns=max_turns, log_step=log_step,
                               before_risk=before_risk, cache=AnswerCache(ws) if ws is not None else None)


def literature_research(model, *, agent: Literal["A2", "A3"], ws, library, requirements, actor: str, drug: str,
                        max_turns: int, log_step, europe_pmc=None, brief=None):
    """A2 (parameter values) or A3 (observed clinical data) over the data plan's literature items. `brief`: the
    project's brief, whose facts (other names of the drug, routes, products, populations, pathways) shape the search."""
    from modeler_agents.evidence_agent import ResearchContext, run_research_per_input
    from modeler_agents.observed_data_agent import run_observed_data
    from modeler_agents.research_brief import project_facts
    from modeler_agents.sources import EuropePMC

    ctx = ResearchContext(ws=ws, library=library, requirements=requirements, actor=actor,
                          europe_pmc=europe_pmc or EuropePMC(transport=public_transport("europe_pmc")),
                          facts=project_facts(brief, drug), web_transport=public_transport("web_search"))
    # A2 searches each open input in its own conversation, side by side (plan 2026-11-05 §3.3)
    runner = run_research_per_input if agent == "A2" else run_observed_data
    return runner(model, ctx, drug=drug, max_turns=max_turns, log_step=log_step)


def public_transport(source: str) -> Any:
    """A public source's transport through the platform's cache of their answers (`modeler_agents.public_cache`: plan
    2026-11-28 phase 3, D4, R8), under `<read root>/_platform/public_cache`; None (the plain client, as before) when the
    API has no read root."""
    read_root = get_settings().read_root
    if not read_root:
        return None
    from modeler_agents.public_cache import CachedTransport

    return CachedTransport(source, platform_settings._folder(read_root) / "public_cache")


def structured_clients() -> tuple[Any, Any, Any]:
    """The free structured sources' clients (PubChem, openFDA, ChEMBL), through the platform's public-source cache;
    tests replace this to answer offline."""
    from modeler_agents.structured_sources import ChEMBL, OpenFDA, PubChem

    return (PubChem(transport=public_transport("pubchem")), OpenFDA(transport=public_transport("openfda")),
            ChEMBL(transport=public_transport("chembl")))


def slot_lookup(ws: Any, budget: Any = None) -> Any:
    """The verifier's public lookup for the room's review (T17): PubChem's molecular weight and T38's public lookup
    (the web search and Europe PMC, read by the project's A2 model), through the platform's public-source cache; tests
    replace this to answer offline. With no model the public lookup answers "lookup unavailable", never a value.
    `budget`: a Data room run's paid caps (`_paid_budget`), which A2's calls then count towards and stop at (T53)."""
    from modeler_agents.slots.public_lookup import public_lookup
    from modeler_agents.slots.verify import combined, pubchem_lookup, timed

    pubchem, _openfda, _chembl = structured_clients()
    model, _problem = project_model("A2", ws)
    if model is not None and budget is not None:
        from modeler_agents.spend import guard_paid

        model = guard_paid(model, budget, platform_settings.PAID_PROVIDERS, "A2")
    read_root = get_settings().read_root
    cache = platform_settings._folder(read_root) / "public_cache" if read_root else None
    return timed(combined(pubchem_lookup(pubchem), public_lookup(model, cache_root=cache)))


def verify_slots(room: Any, lookup: Any, *, compound: str, gfr_ceiling: float | None = None) -> Any:
    """The verifier (T15) over the room's stored slot candidates, the verdicts stored beside them (T17); the GFR
    fraction is checked against the plan's ceiling where one is computed (T44)."""
    from modeler_agents.slots.verify import verify_room

    return verify_room(room, lookup, compound=compound, gfr_ceiling=gfr_ceiling)


def recheck_slot_bounds(room: Any, *, gfr_ceiling: float | None) -> list[str]:
    """The stored slot verdicts' GFR-fraction bounds flags redone against the ceiling (after the kidney reading, T45)."""
    from modeler_agents.slots.verify import recheck_bounds

    return recheck_bounds(room, gfr_ceiling=gfr_ceiling)


def compound_sources(*, ws, library, requirements, drug: str, actor: str, log_step):
    """The compound's values from PubChem, the FDA label and ChEMBL, proposed by code (plan 2026-11-05 §3.3)."""
    from modeler_agents.compound_sources import read_compound_sources

    pubchem, openfda, chembl = structured_clients()
    return read_compound_sources(ws, library, requirements, drug=drug, actor=actor, pubchem=pubchem, openfda=openfda,
                                 chembl=chembl, log_step=log_step)


def sheet_triage(model, *, workbook, sheets, actor: str, max_turns: int, log_step, context: str = ""):
    """A4 on the sheets code left undecided: (context with the accepted and rejected classifications, outcome).
    `context`: what the delivery map says (plan 2026-11-10, R4), as for the readings below."""
    from modeler_agents.sheet_triage import TriageContext, run_triage

    ctx = TriageContext(workbook=workbook, sheets=sheets, actor=actor)
    return ctx, run_triage(model, ctx, max_turns=max_turns, log_step=log_step, context=context)


def sheet_reading(model, *, workbook, sheet: str, drug: str, actor: str, category: str, products, max_turns: int,
                  log_step, context: str = ""):
    """A4 reading one sheet: the reading code accepted (None when it accepted none), the agent's notes, what code
    refused and the outcome."""
    from modeler_agents.sheet_reader import read_sheet

    return read_sheet(model, workbook=workbook, sheet=sheet, drug=drug, actor=actor, category=category, products=products,
                      max_turns=max_turns, log_step=log_step, context=context)


def document_reading(model, *, ws, library, sid: str, drug: str, actor: str, run_id: str, max_turns: int, log_step,
                     context: str = ""):
    """A4 reading one client PDF or Word file (I4) and recording on it what code accepted: (context with what code
    accepted and refused, outcome)."""
    from modeler_agents.document_reader import read_and_record

    return read_and_record(model, ws, library, sid, actor=actor, drug=drug, run_id=run_id, max_turns=max_turns,
                           log_step=log_step, context=context)


def delivery_pass(model, *, ws, library, sids: list[str], drug: str, actor: str, run_id: str, log_step):
    """A4 mapping the files of a delivery together before each is read (plan 2026-11-10, R4): (context with what code
    accepted and refused, outcome); what code accepted is recorded on the delivery map."""
    from modeler_agents.delivery_pass import map_and_record

    return map_and_record(model, ws, library, sids, actor=actor, drug=drug, run_id=run_id, log_step=log_step)


def table_mapping(model, **kw):
    """A4 mapping one redacted table of the intake pipeline (the table mapper, `intake_pipeline_jobs.ports`): the
    mapping spec code's check accepted in a conversation the model ended (None: none), what code rejected, the status
    and usage. The model is shown the redacted table only (no digit of its body); `check` stays with the grid."""
    from modeler_agents.table_mapper import map_table

    return map_table(model, **kw)


def prose_extraction(model, **kw):
    """A4 reading the prose of one file for the intake pipeline (`intake_pipeline_jobs.ports`): the facts code's strict
    check accepted (code's numbers and spans, never the model's), what it refused, the status and usage."""
    from modeler_agents.prose_extractor import extract_prose

    return extract_prose(model, **kw)


def planning(model, *, plan, cpf, rows, actor: str, exploratory: bool, drug: str, max_turns: int, log_step):
    """A5 on the model plan: (context with the plan it drafted and its counts, outcome)."""
    from modeler_agents.planning_agent import PlanningContext, run_planning

    ctx = PlanningContext(plan=plan, cpf=cpf, rows=rows, actor=actor, exploratory=exploratory)
    return ctx, run_planning(model, ctx, drug=drug, max_turns=max_turns, log_step=log_step)


def dataroom_stages() -> tuple[tuple[str, str, str], ...]:
    """The Data room run's stages: (id, what the page says while it runs, the agent that does it or "" for code)."""
    from modeler_agents.dataroom import RUN_STAGES

    return RUN_STAGES


DATAROOM_AGENTS = ("A6", "A7", "A8", "A9", "A10")


def _paid_budget(store, run_id: str) -> Any:
    """The paid models' caps for one Data room run (`platform_settings.PaidCaps`) and the ledger it records each paid
    call to, kept beside the project store (the Data room always has a file root)."""
    from modeler_agents.spend import SpendBudget

    root = str(store.ws.store.root)
    caps = platform_settings.PaidCaps(root).current()
    ledger = platform_settings.PaidSpend(root)
    where = {"tenant_id": store.ws.tenant_id, "project_id": store.ws.project_id, "run_id": run_id}
    return SpendBudget(run_cap=caps["run_usd"], month_cap=caps["month_usd"], run_spent=ledger.run_usd(run_id),
                       month_spent=ledger.month_usd, record=lambda row: ledger.record(row | where))


def reader_version_now(doc, *, ocr: bool) -> str:
    """The `reader_version` a reading of `doc` made now would have; a reading with another one is offered a re-read
    (plan T80)."""
    from modeler_agents.dataroom.checklist_reader import reading_version
    from modeler_project.dataroom.reading_checklists import checklists

    return reading_version(doc, checklists=checklists(), ocr=ocr)


def dataroom_run(store, *, actor: str, stages=None, redo=(), files=None, use_ocr: bool = True,
                 resume: Literal["auto", "now"] | None = None, reread: bool = False) -> dict[str, Any]:
    """The Data room's run on `store` (a `DataRoomStore`): the files read by code (OCR included), then A6 the question, A7
    the files sorted, A8 the extraction, A9 the check and A10 the writing, each on the model the admin console set for it
    (`chat_model`, read for each stage, so a change in the console applies from the next stage); a stage whose agent has
    no model is skipped and says so. `files`: the per-file stages for these paths only (one file extracted again). Its
    progress is the store's `run.json`; the record is returned when it ends (done, failed or paused).

    Each paid model (`platform_settings.PAID_PROVIDERS`) runs behind the run's and the month's caps: reaching one pauses
    the run (`modeler_agents.spend`). `resume`: go on with the paused run where it stopped ("auto": the clock; "now": a
    person, or an administrator's change), `actor` being who resumed it. `reread`: the files named are read anew,
    beside the readings the project uses (plan T80)."""
    import uuid

    from modeler_agents.dataroom import run_room
    from modeler_agents.spend import guard_paid

    run_id = str(store.run().get("run_id") or "") if resume else uuid.uuid4().hex[:12]
    budget = _paid_budget(store, run_id)

    def chat_for(agent: str) -> Any:
        model, problem = project_model(agent, store.ws)
        if model is None:
            return problem or None                       # why, said on the stage it stops; None: agents off
        return guard_paid(model, budget, platform_settings.PAID_PROVIDERS, agent)

    return run_room(store, chat_for=chat_for, actor=actor, stages=stages, redo=redo, files=files or None,
                    use_ocr=use_ocr, resume=resume, run_id=run_id, reread=reread, withheld=lambda: withheld_files(store),
                    verify=lambda room: room_slot_check(room, budget=budget))


def withheld_files(room: Any) -> set[str]:
    """The sha256s of the room's files D-15 withholds now (T47's rule, the one Inputs and the room follow): the slot
    agents never read them (T53)."""
    from modeler_api.deps import blinded_sources
    from modeler_api.room_cache import room_of
    from modeler_project.dataroom.withheld import withheld_of

    hidden = blinded_sources(room.ws)
    return set(withheld_of(room_of(room), hidden).files) if hidden else set()


def room_slot_check(room: Any, budget: Any = None) -> str:
    """The verifier (T15) with the public lookups (T38) over the room's slot candidates, as `slots:verify` runs it; the
    slot stage's last step (T53). Returns what the stage's note says of it."""
    from modeler_project.dataroom.slot_review import compound_name
    from modeler_project.plan import workspace_gfr_ceiling

    drug = compound_name(room)
    if not drug.strip():
        return "not checked against public sources: Start names the drug first"
    got = verify_slots(room, slot_lookup(room.ws, budget), compound=drug, gfr_ceiling=workspace_gfr_ceiling(room.ws))
    from modeler_agents.slots.verify import pending_slots

    pending = pending_slots(got)
    n = sum(len(v) for v in got.values()) - len(pending)
    said = f"{n} {'value' if n == 1 else 'values'} checked against public sources"
    if pending:
        said += f"; {len(pending)} still pending (not finished in time): {', '.join(pending)}"
    return said


def dataroom_estimate(store) -> dict[str, Any]:
    """What the next Data room run would cost on the paid models its agents start on (`modeler_agents.dataroom.cost`):
    every agent's model, the files still to read, and the estimate in dollars (none when no agent is on a paid model)."""
    from modeler_agents.dataroom.cost import estimate, files_to_do, reader_conversations

    models: dict[str, tuple[str, str]] = {}
    # A2: the slot stage's public lookups; reader_second: the second reading's own model, when one is set (T79)
    for agent in (*DATAROOM_AGENTS, "A2", "reader_second"):
        model, _problem = project_model(agent, store.ws)
        if model is not None:
            first = model.models[0] if hasattr(model, "models") else model
            models[agent] = (str(getattr(first, "provider", "")), str(getattr(first, "model", "")))
    root = str(store.ws.store.root)
    caps = platform_settings.PaidCaps(root).current()
    from modeler_agents.dataroom.stages import _used_files

    to_do = files_to_do(store)
    # the slot agents read every file the room uses once the run has read these (an upper bound: some are sorted out)
    # a first reading is several conversations a file (T79); a file with a frozen reading is not in `to_do`
    return estimate(to_do, models, platform_settings.PAID_PROVIDERS, pool_files=len(_used_files(store)) + len(to_do),
                    reading=reader_conversations(store, to_do)) | {
        "run_cap_usd": caps["run_usd"], "month_cap_usd": caps["month_usd"],
        "month_spent_usd": platform_settings.PaidSpend(root).month_usd()}
