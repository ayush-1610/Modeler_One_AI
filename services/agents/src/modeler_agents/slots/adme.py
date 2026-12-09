"""The ADME / elimination slot agent (T16; plan 2026-12-05 slot-first Data room, decisions 1, 3, 4).

Given the ADME building block's slots and the data pool, the model reads the files freely and answers through one submit
tool: the numeric and named slots as T14's (value, unit, quote, file, reason), and elimination as **scenarios**: each a
set of pathways (metabolism by a named enzyme, hepatic metabolism with no enzyme named, renal, biliary) with the fraction
of the drug's elimination each takes (fm for an enzyme, fe for renal excretion unchanged) and its quote and reason. Two
readings of the files are two scenarios, side by side for a person to choose.

The scenario rule (approved by the owner 2026-12-08; UNVERIFIED until the SME signs it off; T16), checked in code, never by the model:
1. every fraction the file states is in its quote, as a fraction or a percentage, and lies in [0, 1];
2. at most one pathway of a scenario is "the remainder": code computes it as 1 minus the others (the model never does
   arithmetic), and refuses it when the others already take all of the elimination;
3. a scenario's fractions sum to 1 within `SUM_TOLERANCE`; otherwise the agent is asked for the missing pathway;
4. a metabolic pathway names its enzyme, and no pathway appears twice in one scenario;
5. a drug the files state is not metabolised stays not metabolised: the scenario quotes those words, and holds no
   metabolic or hepatic pathway (code never adds one, nor a metabolic remainder).
The misreadings `misread` names are refused here as in the Compound agent. Output: candidates stored in the Data room
(`DataRoomStore.put_slot_candidates`); a scenario is the elimination slot's candidate (`ScenarioCandidate`, T14's shape
plus its pathways). Nothing here writes the CPF.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_agents.dataroom.stages import _doc_tools, _loop, _used_files
from modeler_agents.llm import ChatModel, LoopOutcome, Tool, run_tool_loop
from modeler_agents.slots import misread
from modeler_agents.slots.compound import Pool, SlotAnswer, SlotCandidate, _checked, model_values, per_slot
from modeler_intake.room import find_quote
from modeler_project.dataroom.store import DataRoomStore
from pbpk_domain import slots as slot_catalog
from pbpk_domain.slots import Slot

BLOCK = "adme"
STAGE = "slots.adme"
PROMPT_VERSION = "slots-adme-1"
RULE_VERSION = "elimination-scenarios-0.1 (owner approved 2026-12-08; UNVERIFIED for the SME)"
ELIMINATION = "adme.elimination_processes"
SUM_TOLERANCE = 0.02  # a scenario's fractions sum to 1 within this (rounded shares: 33 + 33 + 33 %)
Kind = Literal["metabolism", "hepatic", "renal", "biliary"]
METABOLIC = ("metabolism", "hepatic")
# "not metabolised" as a whole statement: no qualifier ("not extensively metabolised"), no enzyme or route after it
# ("not metabolised by CYP3A4", "to a significant extent"), and no enzyme named in the quote (the room's checklist
# reads the same words more loosely, to tick a box; here they remove every metabolic pathway)
_NOT_METABOLISED = re.compile(
    r"\bnot\s+(?:metaboli[sz]ed|undergo(?:es)?\s+(?:any\s+)?metabolism)\b(?!\s+(?:by|via|through|in|to|at|by\s+the)\b)"
    r"|\b(?:undergoes|shows|has)\s+no\s+(?:hepatic\s+)?metabolism\b"
    r"|\b(?:excreted|eliminated)\s+(?:entirely|completely|wholly)\s+unchanged\b", re.IGNORECASE)
_ENZYME_WORDS = re.compile(r"\b(?:CYP|UGT|FMO|SULT|MAO|AO|CES|NAT)\s?-?\d|\b(?:partly|partially|minor|some)\b",
                           re.IGNORECASE)
_KIND_WORDS = {"metabolism": "metabolism", "hepatic": "hepatic metabolism (enzyme not named)",
               "renal": "renal excretion unchanged", "biliary": "biliary excretion"}


class PathwayAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Kind
    enzyme: str = Field("", description="metabolism only: the enzyme as the file names it, e.g. CYP3A4")
    fraction: float | None = Field(None, description="the share of the drug's elimination as the file states it "
                                                     "(0.7 for 70 %); null for the remainder")
    remainder: bool = Field(False, description="this pathway takes what the others leave; code computes it")
    quote: str = Field("", description="the file's words that state the pathway (and its share), copied exactly")
    file: str = ""
    reason: str


class ScenarioAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    reason: str = Field(description="plain English: why this reading of the files")
    not_metabolised: bool = Field(False, description="the files state the drug is not metabolised")
    basis_quote: str = Field("", description="when not_metabolised: the file's words that say so, copied exactly")
    basis_file: str = ""
    pathways: list[PathwayAnswer] = Field(default_factory=list)


class AdmeAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[SlotAnswer] = Field(default_factory=list)
    scenarios: list[ScenarioAnswer] = Field(default_factory=list)


class Pathway(BaseModel):
    """One pathway of a scenario: its share of elimination, stated (with the quote) or computed by code as the rest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Kind
    enzyme: str = ""
    fraction: float
    computed: bool = False
    quote: str = ""
    file: str = ""
    page: str = ""
    line: int | None = None
    reason: str


class ScenarioCandidate(SlotCandidate):
    """An elimination scenario as the elimination slot's candidate: T14's fields (the value is the scenario in words)
    and its pathways. `metabolised`: False when the files state it is not, True with a metabolic pathway, else None."""

    pathways: tuple[Pathway, ...] = ()
    metabolised: bool | None = None
    rule: str = RULE_VERSION


def adme_slots() -> tuple[Slot, ...]:
    return tuple(s for s in slot_catalog.catalog().slots if s.building_block == BLOCK)


def _g(x: float) -> str:
    return f"{x:g}"


def _name(p: PathwayAnswer | Pathway) -> str:
    return p.enzyme.strip() if p.kind == "metabolism" and p.enzyme.strip() else _KIND_WORDS[p.kind]


def _stated(fraction: float, quote: str) -> bool:
    """The share is in its quote, as written (0.7) or as a percentage (70 %)."""
    return misread.stated_in(fraction, quote) or misread.stated_in(round(fraction * 100, 6), quote)


def _scenario(i: int, s: ScenarioAnswer, pool: Pool) -> tuple[ScenarioCandidate | None, list[str]]:
    where = f"scenario {i + 1} ({s.name})"
    problems: list[str] = []
    located: list[tuple[PathwayAnswer, tuple[str, int] | None]] = []
    if not s.pathways:
        problems.append(f"{where}: give its pathways")
    if s.not_metabolised:
        found = find_quote(pool[s.basis_file][1], s.basis_quote) if s.basis_file in pool else None
        if found is None:
            problems.append(f"{where}: not metabolised needs the file's words that say so (basis_quote, basis_file), "
                            "copied exactly")
        elif not _NOT_METABOLISED.search(s.basis_quote) or _ENZYME_WORDS.search(s.basis_quote):
            problems.append(f"{where}: the quote '{s.basis_quote}' does not say plainly that the drug is not metabolised "
                            "(a qualifier, an enzyme or a partial metabolism is a metabolic pathway): give that pathway")
        if metabolic := [p for p in s.pathways if p.kind in METABOLIC]:
            problems.append(f"{where}: the files state the drug is not metabolised, so it has no metabolic pathway: "
                            f"remove {', '.join(_name(p) for p in metabolic)}")
    seen: set[tuple[str, str]] = set()
    for p in s.pathways:
        label = f"{where}, {_name(p)}"
        key = (p.kind, re.sub(r"[\s-]", "", p.enzyme).upper() if p.kind == "metabolism" else "")
        if key in seen:
            problems.append(f"{label}: listed twice; give each pathway once")
        seen.add(key)
        if p.kind == "metabolism" and not p.enzyme.strip():
            problems.append(f"{label}: name the enzyme as the file does, or give kind 'hepatic' when it names none")
        found = None
        if p.quote or not p.remainder:
            found = find_quote(pool[p.file][1], p.quote) if p.file in pool else None
            if found is None:
                problems.append(f"{label}: the quote is not in {p.file or 'any file'}; copy the file's words exactly")
        if not p.remainder:
            if p.fraction is None:
                problems.append(f"{label}: give its share as the file states it, or mark it as the remainder")
            elif not 0 <= p.fraction <= 1:
                problems.append(f"{label}: a share is between 0 and 1 (70 % is 0.7), not {_g(p.fraction)}")
            elif found is not None and not _stated(p.fraction, p.quote):
                problems.append(f"{label}: the share {_g(p.fraction)} is not in its quote")
        located.append((p, found))
    rests = [p for p in s.pathways if p.remainder]
    if len(rests) > 1:
        problems.append(f"{where}: only one pathway can be the remainder, not {', '.join(_name(p) for p in rests)}")
    if problems:
        return None, problems
    stated = round(sum(p.fraction or 0.0 for p in s.pathways if not p.remainder), 6)
    rest = round(1.0 - stated, 6)
    if rests and rest <= SUM_TOLERANCE:
        return None, [(f"{where}: the stated shares already sum to {_g(stated)}: there is no remainder for "
                       f"{_name(rests[0])}")]
    if not rests and abs(stated - 1.0) > SUM_TOLERANCE:
        return None, [(f"{where}: the shares sum to {_g(stated)}, not 1: name the pathway that takes the remaining "
                       f"{_g(round(1 - stated, 6))}, or mark one pathway as the remainder")]
    pathways = []
    for p, found in located:
        part, line = found if found is not None else ("", None)
        why = p.reason + (f" (the remainder, computed: 1 − {_g(stated)} = {_g(rest)})" if p.remainder else "")
        pathways.append(Pathway(kind=p.kind, enzyme=p.enzyme.strip() if p.kind == "metabolism" else "",
                                fraction=rest if p.remainder else float(p.fraction or 0.0), computed=p.remainder,
                                quote=p.quote.strip(), file=p.file if found else "", page=part, line=line, reason=why))
    metabolised = False if s.not_metabolised else (True if any(p.kind in METABOLIC for p in pathways) else None)
    words = ("not metabolised; " if s.not_metabolised else "") + "; ".join(
        f"{_name(p)} {_g(p.fraction)}" for p in pathways)
    first = next((p for p in pathways if p.file), None)
    if s.not_metabolised:
        part, line = find_quote(pool[s.basis_file][1], s.basis_quote)  # type: ignore[misc]
        quote, file = s.basis_quote.strip(), s.basis_file
    elif first is not None:
        quote, file, part, line = first.quote, first.file, first.page, first.line
    else:
        quote, file, part, line = "", "", "", None
    reason = f"{s.name}: {s.reason}. " + "; ".join(f"{_name(p)} {_g(p.fraction)}: {p.reason}" for p in pathways)
    return ScenarioCandidate(slot_id=ELIMINATION, value=words, quote=quote, file=file, page=part, line=line,
                             reason=reason, pathways=tuple(pathways), metabolised=metabolised), []


def candidates(answer: AdmeAnswer, pool: Pool, slots: Sequence[Slot] | None = None,
               known: misread.Known | None = None) -> tuple[tuple[SlotCandidate, ...], list[str]]:
    """Code's reading of the model's answer: the slots' candidates (checked as T14's, misreadings refused), the
    scenarios that keep the scenario rule as the elimination slot's candidates, and a candidate with no value, saying
    why, for each slot left without one (decision 3)."""
    slots = tuple(slots if slots is not None else adme_slots())
    by_id = {s.id: s for s in slots}
    checked: list[SlotCandidate] = []
    problems: list[str] = []
    refused: dict[str, list[str]] = {}
    for a in answer.slots:
        if a.slot_id == ELIMINATION:
            why = [f"{ELIMINATION}: give the elimination pathways as scenarios, not as a slot value"]
            c = None
        else:
            c, why = _checked(a, by_id.get(a.slot_id), pool)
        problems += why
        refused.setdefault(a.slot_id, []).extend(w.split(": ", 1)[-1] for w in why)
        if c is not None:
            checked.append(c)
    for i, s in enumerate(answer.scenarios):
        c, why = _scenario(i, s, pool)
        problems += why
        refused.setdefault(ELIMINATION, []).extend(why)
        if c is not None:
            checked.append(c)
    return per_slot(slots, checked, refused, known), problems


_SYSTEM = """You fill the ADME (elimination) building block of a PBPK model (PK-Sim) from a client's files.
You are given the slots and the files. Read the files with the tools, then submit once with submit_adme.
- slots: one entry per slot other than the elimination processes: the value as the file writes it, its unit, the quote
  (the file's words, copied exactly), the file and a short plain-English reason; a slot the files do not give: value
  null, and say so. Two different values for one slot: submit both. Never compute or convert a value.
- scenarios: the elimination pathways. A scenario lists each pathway (kind metabolism with its enzyme; hepatic when the
  file names no enzyme; renal for excretion unchanged in urine; biliary) with the share of the drug's elimination the
  file states for it (0.7 for "70 %"), its quote and its reason. At most one pathway may be the remainder (what the others
  leave): mark it remainder and give no share; code computes it. If the files state the drug is not metabolised, set
  not_metabolised with the quote that says so, and give no metabolic pathway. When the files support two readings (two
  sources disagree on the shares), give two scenarios."""


def _task(slots: Sequence[Slot], pool: Pool) -> str:
    lines = ["Slots:"]
    for s in slots:
        lines.append(f"- {s.id}: {s.label}" + (f" [{s.unit}]" if s.unit else "")
                     + (" (answer as scenarios)" if s.id == ELIMINATION else ""))
    lines.append("\nFiles in the pool: " + ", ".join(pool) if pool else "\nThe pool has no readable file.")
    return "\n".join(lines)


def fill_adme(model: ChatModel, pool: Pool, *, slots: Sequence[Slot] | None = None,
              loop: Callable[..., LoopOutcome] | None = None, known: misread.Known | None = None
              ) -> tuple[tuple[SlotCandidate, ...], LoopOutcome]:
    """Ask the model for the ADME slots from the pool; the candidates are code's reading of its last answer."""
    slots = tuple(slots if slots is not None else adme_slots())
    saved: list[AdmeAnswer] = []

    def submit(**arguments: Any) -> str:
        try:
            answer = AdmeAnswer.model_validate(arguments)
        except ValueError as exc:
            return f"not saved: the answer does not fit the form: {str(exc)[:800]}"
        _, problems = candidates(answer, pool, slots)
        saved[:] = [answer]
        if problems:
            return ("saved, with problems; fix them and submit again (or leave out what cannot be fixed):\n- "
                    + "\n- ".join(problems[:30]))
        return "saved"

    tool = Tool("submit_adme", "Submit the ADME slots and the elimination scenarios: {slots: [{slot_id, value, unit, "
                "quote, file, reason}], scenarios: [{name, reason, not_metabolised, basis_quote, basis_file, pathways: "
                "[{kind, enzyme, fraction, remainder, quote, file, reason}]}]}.", AdmeAnswer.model_json_schema(), submit)
    kw: dict[str, Any] = {"system": _SYSTEM, "user": _task(slots, pool), "tools": [*_doc_tools(dict(pool)), tool]}
    outcome = loop(saved, **kw) if loop else run_tool_loop(model, on_restart=saved.clear, **kw)
    answer = saved[0] if saved else AdmeAnswer()
    return candidates(answer, pool, slots, known)[0], outcome


def run_adme(store: DataRoomStore, model: ChatModel, *, actor: str, pool: Pool | None = None,
             inputs: str = "") -> tuple[SlotCandidate, ...]:
    """The ADME agent over the room's pool, its candidates stored as the agent's (scenarios with their pathways)."""
    pool = _used_files(store) if pool is None else pool

    def loop(saved: list[BaseModel], **kw: Any) -> LoopOutcome:
        return _loop(store, STAGE, "", model, saved, **kw)

    got, outcome = fill_adme(model, pool, loop=loop, known=model_values(store))
    who = outcome.answered_by or getattr(model, "label", "") or f"{model.provider}/{model.model}"
    ident = outcome.answered_on or f"{model.provider}/{model.model}"
    store.put_slot_candidates(BLOCK, [c.model_dump(mode="json") for c in got],
                              agent={"model": ident, "label": who, "prompt": PROMPT_VERSION, "by": actor,
                                     "inputs": inputs if outcome.status != "LLM_UNAVAILABLE" else "",
                                     "rule": RULE_VERSION})
    store.record_author(stage=STAGE, file="", model=who, identity=ident, prompt=PROMPT_VERSION)
    return got
