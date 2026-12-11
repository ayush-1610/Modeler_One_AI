"""The room's slot stage (T53; T19-M1; plan 2026-12-05 slot-first Data room, decisions 1, 4): the slot agents run in the
Data room's run, after the extraction and its check, so the review queue (T17) has candidates.

One stage, `slots`, on A8's model (the agent that extracts the room's values): the Compound (T14), ADME (T16),
Administration (T39), Events (T40) and Population (T41) agents in that order, then the verifier (T15) with the public
lookups (T38) over what they proposed. A model outage pauses the run at this stage with A8 named (`stages._loop`), and a
resume goes on here: a block already done is not asked again (below).

- **One fact store (T85; spec 2026-12-10 §5.6).** The Compound and Administration agents read the room's frozen facts
  (`slot_facts`: the extractions' facts as the room checks them, `assemble.read_facts`), never the raw files, so the slot
  map, the dose card and the send read one set of facts (T66: 389.93 mg in the slots, no salt in the room). The fields
  each slot reads are `SLOT_FIELDS`; every one is a reading checklist item's field but those `NO_CHECKLIST_ITEM` names.
  The ADME, Events and Population agents still read the pool's files (T86).
- **D-15 (T47).** A file the project's rule withholds until the MAP is signed (`withheld`, the API's `dataroom.withheld`
  rule, the one Inputs and the room follow) is not in the pool and its facts are not in `slot_facts`: no agent reads it,
  and a quote from it is refused by the agents' own check that the quote is in a file (or a fact) they were given. It is
  asked when the stage starts, after the triage that can tie a file to a blinded study.
- **Candidates only (T17).** Each agent stores its candidates in the room (`DataRoomStore.put_slot_candidates`); nothing
  here writes the CPF: a person's choice does.
- **Idempotent.** A block's inputs (its prompt and rule version, the slot catalog, the values the CPF holds, the drug's
  name, the model, and what it reads: the facts of its fields, or the pool's files by path and sha256) are hashed and
  kept beside its candidates (`agent.inputs`, only for an answer the conversation finished): with the same inputs the
  stored candidates stand and no model is asked, unless the run redoes the stage. The verifier runs on each run (its
  lookup's model or the GFR ceiling may have changed), its public answers cached by the platform (PubChem's transport,
  T38's lookup cache).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from collections.abc import Set as AbstractSet
from typing import Any

from modeler_agents.dataroom.stages import _used_files
from modeler_agents.llm import ChatModel
from modeler_agents.slots import adme, administration, compound, events, population
from modeler_agents.slots.compound import Pool, model_values
from modeler_project.dataroom import room_inputs
from modeler_project.dataroom.answer_cache import stable_sha256
from modeler_project.dataroom.assemble import read_facts
from modeler_project.dataroom.model import CheckedFact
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


# T85: the fact fields each slot of the fact-reading blocks is read from (catalog coverage: each is a reading checklist
# item's field, `test_every_file_slot_has_a_checklist_item`)
SLOT_FIELDS: dict[str, tuple[str, ...]] = {**compound.FIELDS, **administration.FIELDS}
# a slot whose fill rule reads the client's files that no checklist item reads yet: an item for it is the owner's call
NO_CHECKLIST_ITEM: dict[str, str] = {
    "compound.other_parameters": ("other compound parameters by their PK-Sim name: no reading checklist item asks for them, "
                                  "so the agent is not asked (spec §5.6: an item is added with the owner's approval)"),
}


def slot_facts(store: DataRoomStore, *, withheld: AbstractSet[str]) -> tuple[CheckedFact, ...]:
    """The facts the slot agents may use (T85): the room's frozen facts as the room checks them (`assemble.read_facts`
    over `room_inputs`: the facts the dose card, the clinical sets and the send read), those that pass, less the facts of
    the files D-15 withholds (`withheld`: their sha256s)."""
    return tuple(f for f in read_facts(room_inputs(store))
                 if f.ok and f.chip is not None and f.chip.sha256 not in withheld)


def _reads_facts(module: Any) -> bool:
    return getattr(module, "FIELDS", None) is not None


def _of_block(module: Any, facts: Sequence[CheckedFact]) -> tuple[CheckedFact, ...]:
    """The facts of the fields a fact-reading block's slots are read from, in the reading's order."""
    fields = {f for got in module.FIELDS.values() for f in got}
    return tuple(f for f in facts if f.fact.field in fields)


def _identity(model: ChatModel) -> str:
    """The model a block is asked of, as its inputs name it: a chain's first model (not the one free now, which varies)."""
    first = model.models[0] if hasattr(model, "models") and getattr(model, "models", None) else model
    return f"{getattr(first, 'provider', '')}/{getattr(first, 'model', '')}"


def inputs_key(store: DataRoomStore, module: Any, pool: Pool, model: ChatModel,
               facts: Sequence[CheckedFact] | None = None) -> str:
    """Every input that can change a block's candidates, hashed: the same inputs give the same candidates. A block that
    reads facts (`facts`, T85) is keyed by those facts (each as checked: its field, value, quote, file and place) in
    place of the pool's files."""
    read: dict[str, Any] = ({"facts": [f.model_dump(mode="json") for f in facts]} if facts is not None else
                            {"pool": sorted((path, f.sha256, f.state) for path, (f, _doc) in pool.items())})
    return stable_sha256({
        "block": module.BLOCK, "prompt": module.PROMPT_VERSION, "rule": getattr(module, "RULE_VERSION", ""),
        "catalog": slot_catalog.catalog().version, **read,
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
    facts = slot_facts(store, withheld=hidden) if pool else ()
    asked, kept, filled = 0, 0, 0
    for i, (block, module, run) in enumerate(AGENTS):
        mine = _of_block(module, facts) if _reads_facts(module) else None
        key = inputs_key(store, module, pool, model, mine)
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
            read: dict[str, Any] = {"facts": mine} if mine is not None else {"pool": pool}
            got = [c.model_dump(mode="json") for c in run(store, model, actor=actor, inputs=key, **read)]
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


__all__ = ["AGENTS", "NO_CHECKLIST_ITEM", "SLOT_FIELDS", "fill_slots", "inputs_key", "slot_facts"]
