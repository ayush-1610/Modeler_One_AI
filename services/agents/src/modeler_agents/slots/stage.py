"""The room's slot stage (T53; T19-M1; plan 2026-12-05 slot-first Data room, decisions 1, 4): the slot agents run in the
Data room's run, after the extraction and its check, so the review queue (T17) has candidates.

One stage, `slots`, on A8's model (the agent that extracts the room's values): the Compound (T14), ADME (T16),
Administration (T39), Events (T40) and Population (T41) agents in that order, each over the room's pool, then the
verifier (T15) with the public lookups (T38) over what they proposed. A model outage pauses the run at this stage with
A8 named (`stages._loop`), and a resume goes on here: a block already done is not asked again (below).

- **D-15 (T47).** A file the project's rule withholds until the MAP is signed (`withheld`, the API's `dataroom.withheld`
  rule, the one Inputs and the room follow) is not in the pool: no agent reads it, and a quote from it is refused by the
  agents' own check that the quote is in a file of the pool. It is asked when the stage starts, after the triage that can
  tie a file to a blinded study.
- **Candidates only (T17).** Each agent stores its candidates in the room (`DataRoomStore.put_slot_candidates`); nothing
  here writes the CPF: a person's choice does.
- **Idempotent.** A block's inputs (its prompt and rule version, the slot catalog, the pool's files by path and sha256,
  the values the CPF holds, the drug's name, the model) are hashed and kept beside its candidates (`agent.inputs`, only
  for an answer the conversation finished): with the same inputs the stored candidates stand and no model is asked,
  unless the run redoes the stage. The verifier runs on each run (its lookup's model or the GFR ceiling may have
  changed), its public answers cached by the platform (PubChem's transport, T38's lookup cache).
"""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Set as AbstractSet
from typing import Any

from modeler_agents.dataroom.stages import _used_files
from modeler_agents.llm import ChatModel
from modeler_agents.slots import adme, administration, compound, events, population
from modeler_agents.slots.compound import Pool, model_values
from modeler_project.dataroom.answer_cache import stable_sha256
from modeler_project.dataroom.slot_review import compound_name
from modeler_project.dataroom.store import DataRoomStore
from pbpk_domain import slots as slot_catalog

# (block, the agent's module, its entry point), in the order they run: the Compound agent's dose before Administration
AGENTS: tuple[tuple[str, Any, Callable[..., Any]], ...] = (
    (compound.BLOCK, compound, compound.run_compound),
    (adme.BLOCK, adme, adme.run_adme),
    (administration.BLOCK, administration, administration.run_administration),
    (events.BLOCK, events, events.run_events),
    (population.BLOCK, population, population.run_population),
)


def _identity(model: ChatModel) -> str:
    """The model a block is asked of, as its inputs name it: a chain's first model (not the one free now, which varies)."""
    first = model.models[0] if hasattr(model, "models") and getattr(model, "models", None) else model
    return f"{getattr(first, 'provider', '')}/{getattr(first, 'model', '')}"


def inputs_key(store: DataRoomStore, module: Any, pool: Pool, model: ChatModel) -> str:
    """Every input that can change a block's candidates, hashed: the same inputs give the same candidates."""
    return stable_sha256({
        "block": module.BLOCK, "prompt": module.PROMPT_VERSION, "rule": getattr(module, "RULE_VERSION", ""),
        "catalog": slot_catalog.catalog().version,
        "pool": sorted((path, f.sha256, f.state) for path, (f, _doc) in pool.items()),
        "known": {k: [list(v) for v in vals] for k, vals in sorted(model_values(store).items())},
        "drug": compound_name(store), "model": _identity(model)})


def fill_slots(store: DataRoomStore, model: ChatModel, *, actor: str, redo: bool, step: Callable[..., None],
               withheld: Callable[[], AbstractSet[str]] | None = None,
               verify: Callable[[DataRoomStore], str] | None = None, already: int = 0, **_: Any) -> str:
    """The `slots` stage: each slot agent over the pool less the files D-15 withholds (`withheld`: their sha256s), then
    `verify` (the verifier with the public lookups; the API's, which knows the drug, its lookup model and the GFR
    ceiling). `already`: the blocks this run finished before a pause (they run in order), kept on its resume even when
    the stage is redone. Returns the stage's note."""
    hidden = set(withheld()) if withheld else set()
    pool = {path: got for path, got in _used_files(store).items() if got[0].sha256 not in hidden}
    held = len({f.sha256 for f in store.files() if f.sha256 in hidden})
    asked, kept, filled = 0, 0, 0
    for i, (block, module, run) in enumerate(AGENTS):
        key = inputs_key(store, module, pool, model)
        stored = store.slot_candidates(block)
        if stored and (i < already or not redo and (stored.get("agent") or {}).get("inputs") == key):
            kept += 1
            got = stored.get("candidates") or []
        elif not pool:
            # nothing left to read (every file withheld, D-15): what was read before is no longer shown, nor asked
            if stored and stored.get("candidates"):
                store.put_slot_candidates(block, [], agent={"model": "", "label": "", "prompt": module.PROMPT_VERSION,
                                                            "by": actor, "inputs": key})
            got = []
        else:
            got = [c.model_dump(mode="json") for c in run(store, model, actor=actor, pool=pool, inputs=key)]
            asked += 1
        filled += sum(1 for c in got if c.get("value") is not None or c.get("pathways"))
        step(i + 1, len(AGENTS), block)
    files = f"{len(pool)} {'file' if len(pool) == 1 else 'files'}"
    said = [f"{filled} {'value' if filled == 1 else 'values'} proposed from {files} for a person to review"
            if pool else "no file to read the model's inputs from"]
    if kept:
        said.append(f"{kept} of {len(AGENTS)} blocks kept: their inputs are unchanged")
    if held:
        said.append(f"{held} {'file' if held == 1 else 'files'} withheld until the MAP is signed (D-15) not read")
    if verify is not None and pool:
        # every run: the lookup's model or the GFR ceiling may have changed; its public answers are cached
        said.append(verify(store))
    return "; ".join(s for s in said if s)


__all__ = ["AGENTS", "fill_slots", "inputs_key"]
