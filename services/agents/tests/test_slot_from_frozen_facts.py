"""T85: one fact store, part 1 (spec 2026-12-10 §5.6, plan 2026-12-11 §T85). The Compound and Administration slot agents
read the room's frozen facts, not the raw files: the model is offered no file tool, the molecular weight and the dose are
worked out by code from the same facts the dose card reads, with one salt rule (`identity.to_base`). Project 1's files
are the validation set's own (metformin hydrochloride, MW 165.62 salt / 129.16 base, 500 mg of the salt = 389.93 mg of
the base); its molecular weights are read by code (T76) as the frozen reading holds them. Scripted models only."""

from __future__ import annotations

import ast
import copy
import inspect
import json
from pathlib import Path
from typing import Any

import pytest

from modeler_agents.llm import ChatResult, ToolCall
from modeler_agents.slots import compound, stage
from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom import DataRoomStore, dosecard, room_view
from modeler_project.dataroom.code_readers import read_by_code
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.reading_checklists import checklists
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace
from pbpk_domain import slots as slot_catalog

pytestmark = pytest.mark.req("T85")

ROOT = Path(__file__).resolve().parents[3]
PACKAGE_1 = ROOT / "validation/projects/01-metformin-vbe/client-delivery/HGL-MET-101 data package"
DS = "CMC/Drug substance summary metformin hydrochloride.pdf"
CSR = "Clinical/HGL-MET-101 CSR synopsis.pdf"
PROTOCOL = "Clinical/HGL-MET-101 protocol synopsis.docx"
DOSE_LINE = "One tablet of 500 mg metformin hydrochloride (equivalent to 390 mg metformin)"
LOGP_QUOTE = "log P (octanol/water) | -1.43"
DESIGN_QUOTE = "Open-label, randomised, single-dose, two-period, two-sequence crossover; washout 7 days."
FILE_TOOLS = {"outline", "read_lines", "search"}


class Recording:
    """Answers each block's submit tool from `answers` (by tool name; nothing for a block it has no answer for) and keeps
    every request it is sent: the tools it is offered and the messages."""

    provider, model = "scripted", "facts-v1"

    def __init__(self, answers: dict[str, list[dict[str, Any]]] | None = None):
        self.answers = {k: list(v) for k, v in (answers or {}).items()}
        self.requests: list[tuple[list[dict[str, Any]], list[str]]] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        names = [t["function"]["name"] for t in tools]
        self.requests.append((copy.deepcopy(messages), names))
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]) == "saved":
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(n for n in names if n.startswith("submit_"))
        script = self.answers.get(submit) or [{"slots": []}]
        answer = script.pop(0) if len(script) > 1 else script[0]
        return ChatResult(content="", tool_calls=(ToolCall(id=f"c{len(self.requests)}", name=submit, arguments=answer,
                                                           raw_arguments=json.dumps(answer)),),
                          finish_reason="tool_calls", usage={}, model=self.model)

    def submitted(self) -> list[str]:
        """The blocks asked, once per conversation (its first request ends with the task, not a tool's answer)."""
        return [next(n for n in names if n.startswith("submit_")) for msgs, names in self.requests
                if msgs[-1]["role"] == "user"]


def _project_1(tmp_path, *, files: tuple[str, ...] = (DS, CSR, PROTOCOL)) -> DataRoomStore:
    """Project 1's drug substance summary, CSR synopsis and protocol synopsis, read, with the facts a frozen reading
    gives the room: the molecular weights as code reads them (T76) and the quoted facts the reader states."""
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    for name in files:
        store.add_upload(name, (PACKAGE_1 / name).read_bytes(), by="user:m")
    read_uploads(store, use_ocr=False)
    sha = {f.path: f.sha256 for f in store.files()}
    facts: dict[str, list[Fact]] = {
        DS: [r.fact.model_copy(update={"file": DS}) for r in read_by_code(
            store.doc(sha[DS]), checklists().for_types(["drug_substance_summary"]))] + [
            Fact(field="substance.salt", value="hydrochloride", quote="Metformin hydrochloride", file=DS),
            Fact(field="substance.logp", value="-1.43", quote=LOGP_QUOTE, file=DS)],
        CSR: [Fact(field="study.dose", subject="HGL-MET-101", value="500", unit="mg", quote=DOSE_LINE, file=CSR)],
        PROTOCOL: [Fact(field="study.design", subject="HGL-MET-101", value="single-dose", quote=DESIGN_QUOTE, file=PROTOCOL),
                   Fact(field="study.route", subject="HGL-MET-101", value="oral",
                        quote="after a single oral dose under fasting conditions", file=PROTOCOL)]}
    for path in files:
        store.put_extraction(Extraction(file=path, facts=facts[path]), sha[path], agent={"agent": "reader", "model": "recorded"})
    return store


def _fill(store: DataRoomStore, model: Recording, **kw: Any) -> str:
    return stage.fill_slots(store, model, actor="user:m", redo=kw.pop("redo", False), step=lambda *_a, **_k: None, **kw)


def _candidates(store: DataRoomStore, block: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for c in (store.slot_candidates(block) or {}).get("candidates", []):
        out.setdefault(c["slot_id"], []).append(c)
    return out


LOGP = {"slot_id": "compound.lipophilicity", "value": -1.43, "unit": "dimensionless", "file": DS, "quote": LOGP_QUOTE,
        "reason": "the drug substance summary states log P"}
ROUTE = {"slot_id": "administration.route", "value": "oral", "unit": "", "file": PROTOCOL,
         "quote": "after a single oral dose under fasting conditions", "reason": "the objective says oral"}
DOSES = {"slot_id": "administration.number_of_doses", "value": 1, "unit": "", "file": PROTOCOL, "quote": DESIGN_QUOTE,
         "reason": "a single-dose design"}


def test_compound_slots_make_no_file_reads(tmp_path):
    store = _project_1(tmp_path)
    model = Recording({"submit_compound": [{"slots": [LOGP]}], "submit_administration": [{"slots": [ROUTE, DOSES]}]})
    _fill(store, model)
    asked = [(msgs, names) for msgs, names in model.requests if any(n in ("submit_compound", "submit_administration")
                                                                     for n in names)]
    assert {n for _m, names in asked for n in names} == {"submit_compound", "submit_administration"}
    assert not FILE_TOOLS & {n for _m, names in asked for n in names}       # no outline, read_lines or search
    # what each agent is given is the facts the reading found, quoted, with their files
    compound_user = next(m for msgs, names in asked if "submit_compound" in names for m in msgs if m["role"] == "user")
    assert LOGP_QUOTE in compound_user["content"] and DS in compound_user["content"]
    assert "165.62" not in compound_user["content"]                       # the MW is code's: never the model's to read
    admin_user = next(m for msgs, names in asked if "submit_administration" in names for m in msgs if m["role"] == "user")
    assert DESIGN_QUOTE in admin_user["content"] and LOGP_QUOTE not in admin_user["content"]
    got = _candidates(store, "compound")
    (logp,) = got["compound.lipophilicity"]
    assert logp["value"] == -1.43 and logp["file"] == DS and (logp["page"], logp["line"]) == ("p1", 10)
    adm = _candidates(store, "administration")
    assert [c["value"] for c in adm["administration.route"]] == ["oral"]
    assert [c["value"] for c in adm["administration.number_of_doses"]] == [1]
    # a quote no fact holds is refused: the agent reads only what the reading found
    invented = {**LOGP, "quote": "log P -1.43 at pH 7.4"}
    store2 = _project_1(tmp_path / "again")
    model2 = Recording({"submit_compound": [{"slots": [invented]}, {"slots": [invented]}]})
    _fill(store2, model2)
    (refused,) = _candidates(store2, "compound")["compound.lipophilicity"]
    assert refused["value"] is None and "no fact of" in refused["reason"]


def test_slot_and_dose_card_agree_on_base_dose(tmp_path):
    store = _project_1(tmp_path)
    _fill(store, Recording())
    got = _candidates(store, "compound")
    (dose,) = got["administration.dose"]
    card = room_view(store).dose_card
    assert card is not None and card.mw_salt == 165.62 and card.mw_base == 129.16
    assert dose["value"] == card.dose_as_base_mg == pytest.approx(389.93, abs=0.01)     # 500 × 129.16 / 165.62
    assert dose["unit"] == "mg" and dose["form"] == "base" and dose["stated_value"] == 500 and dose["stated_form"] == "salt"
    assert dose["file"] == CSR and dose["quote"] == DOSE_LINE and "129.16" in dose["reason"] and "165.62" in dose["reason"]
    # the molecular weight is the free base's, from the pair the file states
    assert [c["value"] for c in got["compound.molecular_weight"]] == [129.16]
    # the dose card on the facts alone gives the same: one reading, one rule
    facts = stage.slot_facts(store, withheld=set())
    alone, _ = dosecard.dose_card(facts)
    assert alone is not None and alone.dose_as_base_mg == dose["value"]


def _base_over_salt(node: ast.BinOp) -> bool:
    """A division with a base's quantity on one side and a salt's on the other: the salt rule's ratio."""
    def words(n: ast.AST) -> str:
        return " ".join([x.id for x in ast.walk(n) if isinstance(x, ast.Name)]
                        + [x.attr for x in ast.walk(n) if isinstance(x, ast.Attribute)]).lower()
    if not isinstance(node.op, ast.Div):
        return False
    left, right = words(node.left), words(node.right)
    return ("base" in left and "salt" in right) or ("salt" in left and "base" in right)


def test_salt_rule_single_place():
    from modeler_project import identity

    folders = [ROOT / "services/agents/src/modeler_agents/slots", ROOT / "services/agents/src/modeler_agents/dataroom",
               ROOT / "packages/project-model/src/modeler_project/dataroom"]
    found = []
    for folder in folders:
        for path in sorted(folder.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            found += [f"{path.relative_to(ROOT)}:{n.lineno}" for n in ast.walk(tree)
                      if isinstance(n, ast.BinOp) and _base_over_salt(n)]
    assert found == []                                    # MW(base) / MW(salt) is written once: identity.to_base
    assert "mw_base / mw_salt" in inspect.getsource(identity.to_base)
    # the dose card and the slot agents' molecular weight and dose go through it
    assert "to_base(" in inspect.getsource(dosecard.dose_card) and "to_base(" in inspect.getsource(dosecard.base_ratio)
    assert "dose_card(" in inspect.getsource(compound.dose_candidates)
    assert "to_base(" in inspect.getsource(compound.mw_candidates)


def test_every_file_slot_has_a_checklist_item():
    items = {i.field for c in checklists().by_type.values() for i in c.items}
    fact_blocks = {m.BLOCK for _b, m, _r in stage.AGENTS if getattr(m, "FIELDS", None) is not None}
    assert fact_blocks == {"compound", "administration"}             # T85's; the other blocks are T86's
    file_slots = [s for s in slot_catalog.catalog().slots if s.preferred_source == "client"
                  and (s.building_block in fact_blocks or s.salt_sensitive)]
    assert {s.id for s in file_slots} >= {"compound.molecular_weight", "administration.dose", "administration.route"}
    no_item = {s.id: stage.SLOT_FIELDS.get(s.id, ()) for s in file_slots
               if not stage.SLOT_FIELDS.get(s.id) or not set(stage.SLOT_FIELDS[s.id]) <= items}
    # one slot no checklist item reads yet: compound parameters by their PK-Sim name (an item for it is the owner's call)
    assert no_item == {"compound.other_parameters": ()} and set(stage.NO_CHECKLIST_ITEM) == {"compound.other_parameters"}


def test_a_withheld_files_facts_are_left_out_and_the_key_follows_the_facts(tmp_path):
    store = _project_1(tmp_path)
    sha = {f.path: f.sha256 for f in store.files()}
    every = stage.slot_facts(store, withheld=set())
    assert {f.chip.file for f in every} == {DS, CSR, PROTOCOL} and all(f.ok for f in every)
    kept = stage.slot_facts(store, withheld={sha[CSR]})
    assert {f.chip.file for f in kept} == {DS, PROTOCOL}
    model = Recording({"submit_compound": [{"slots": [LOGP]}]})
    _fill(store, model)
    first = model.submitted()
    assert first.count("submit_compound") == 1
    # a file with no fact changes neither block's facts: the Compound and Administration blocks are kept
    store.add_upload("notes.md", b"# Notes\n\nNothing about the drug here.\n", by="user:m")
    read_uploads(store, use_ocr=False)
    model.requests.clear()
    _fill(store, model)
    assert "submit_compound" not in model.submitted() and "submit_administration" not in model.submitted()
    # D-15 withholds the CSR synopsis: its dose is no longer a fact, so the Compound block is worked out again
    model.requests.clear()
    _fill(store, model, withheld=lambda: {sha[CSR]})
    assert "submit_compound" in model.submitted()
    assert "administration.dose" not in {k for k, v in _candidates(store, "compound").items() if any(c["value"] for c in v)}
