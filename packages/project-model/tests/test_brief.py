"""T-41: the Project Brief, its locking rule, identity resolution and the document library."""

from __future__ import annotations

import json

import httpx
import pytest

from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.brief import (
    Citation,
    FieldRecord,
    FieldStatus,
    ProjectBrief,
    add_question,
    coerce,
    definition_of,
    empty_brief,
    parse_path,
    set_record,
    validate_brief,
)
from modeler_project.brief_ops import EditError, agent_set, check_structure, edit_field, locked, resolve_identity, save_brief
from modeler_project.documents import DocumentLibrary
from modeler_project.identity import IdentityError, fetch_pubchem, from_smiles

pytestmark = pytest.mark.req("T-41")

DAPA_SMILES = "CCOC1=CC=C(C=C1)CC2=C(C=CC(=C2)[C@H]3[C@@H]([C@H]([C@@H]([C@H](O3)CO)O)O)O)Cl"
SHA = "a" * 64


def _cite(quote="single oral dose of 50 mg"):
    return (Citation(doc_sha256=SHA, page=1, quote=quote),)


def test_paths_and_coercion():
    assert parse_path("drug.salt_form") == (None, 0, "drug.salt_form")
    assert parse_path("products[2].role") == ("products", 2, "role")
    with pytest.raises(ValueError):
        parse_path("products[0].colour")
    assert coerce(definition_of("scenarios[0].dose"), "50 mg") == 50.0
    assert coerce(definition_of("products[0].role"), "rld") == "RLD"
    assert coerce(definition_of("qoi.applications"), ["APP-12"]) == ["APP-12 food effect"]
    with pytest.raises(ValueError, match="not one of"):
        coerce(definition_of("drug.modality"), "peptide-ish")


def test_empty_brief_needs_the_required_fields_before_approval():
    brief = empty_brief("Dapagliflozin", by="u1")
    assert brief.get("drug.name").status is FieldStatus.ENTERED
    codes = {(i.code, i.path) for i in validate_brief(brief)}
    assert ("REQUIRED_MISSING", "qoi.text") in codes and ("REQUIRED_MISSING", "scenarios") in codes
    # the proposal notes are kept for the report and never required (redesign §3.1)
    for path in ("drug.name", "proj.title", "proj.type", "products", "data_plan"):
        assert ("REQUIRED_MISSING", path) not in codes, path


def test_people_lock_fields_and_agents_cannot_overwrite_them():
    brief = empty_brief("X", by="u1")
    brief = agent_set(brief, "scenarios[0].dose", value="50", unit="mg", citations=_cite(), status=FieldStatus.EXTRACTED,
                      confidence="A", by="agent:a1")
    brief = edit_field(brief, "scenarios[0].dose", value=100, status=FieldStatus.EDITED, note="amendment 2 raised the dose",
                       by="u1")
    assert locked(brief, "scenarios[0].dose") and brief.value("scenarios[0].dose") == 100.0
    with pytest.raises(EditError, match="does not overwrite|do not overwrite"):
        agent_set(brief, "scenarios[0].dose", value="50", unit="mg", citations=_cite(), status=FieldStatus.EXTRACTED,
                  confidence="A", by="agent:a1")
    with pytest.raises(EditError, match="person only"):
        agent_set(brief, "acceptance.tier", value="high", unit=None, citations=_cite(), status=FieldStatus.EXTRACTED,
                  confidence="A", by="agent:a1")
    for path in ("m15.influence_rating", "m15.consequence_rating"):
        with pytest.raises(EditError, match="person only"):
            agent_set(brief, path, value="high", unit=None, citations=_cite(), status=FieldStatus.EXTRACTED,
                      confidence="A", by="agent:a1")
    # why the stricter tier fits: an agent drafts it (the owner, 2026-11-06), never sets it; a draft is not a value
    with pytest.raises(EditError, match="drafted by an agent only"):
        agent_set(brief, "m15.risk_justification", value="the label rests on the model", unit=None, citations=_cite(),
                  status=FieldStatus.EXTRACTED, confidence="A", by="agent:a1")
    drafted = agent_set(brief, "m15.risk_justification", value="the label rests on the model", unit=None, citations=_cite(),
                        status=FieldStatus.DRAFTED, confidence=None, by="agent:a1")
    assert drafted.get("m15.risk_justification").status is FieldStatus.DRAFTED and drafted.value("m15.risk_justification") is None


def test_an_edit_needs_no_reason_and_answers_the_fields_open_question():
    """D-27 (`p1-why` dropped): the record keeps who and when; the field's open question is answered by the edit."""
    brief = add_question(empty_brief("X", by="u1"), "drug.cas", "Which CAS number?", raised_by="agent:a1")
    brief = edit_field(brief, "drug.cas", value="461432-26-8", status=FieldStatus.EDITED, by="u1")
    record = brief.get("drug.cas")
    assert (record.value, record.status, record.by, record.note) == ("461432-26-8", FieldStatus.EDITED, "u1", "")
    assert record.at is not None and not [i for i in validate_brief(brief) if i.path == "drug.cas"]
    assert [(q.status, q.answer) for q in brief.questions] == [("answered", "set to 461432-26-8 by u1")]
    cleared = edit_field(add_question(brief, "drug.code", "Which code?", raised_by="a"), "drug.code",
                         status=FieldStatus.MISSING, by="u1")
    assert cleared.questions[-1].status == "open"                         # clearing a field answers nothing


def test_group_items_append_in_order():
    brief = empty_brief("X", by="u1")
    brief = agent_set(brief, "products[0].name", value="Forxiga 10 mg", unit=None, citations=_cite(),
                      status=FieldStatus.EXTRACTED, confidence="A", by="a")
    with pytest.raises(ValueError, match="first"):
        set_record(brief, "products[2].name", brief.get("products[0].name"))
    assert len(brief.groups["products"]) == 1


def test_structure_check_computes_mw_and_flags_a_disagreeing_stated_mw():
    identity = from_smiles(DAPA_SMILES)
    assert identity.formula == "C21H25ClO6" and identity.halogens["Cl"] == 1 and abs(identity.mw - 408.88) < 0.01
    brief = edit_field(empty_brief("Dapagliflozin", by="u"), "drug.smiles", value=DAPA_SMILES,
                       status=FieldStatus.EDITED, note="from the label", by="u")
    computed, _ = check_structure(brief, by="system")
    assert computed.get("drug.mw_free_base").status is FieldStatus.COMPUTED
    wrong = edit_field(brief, "drug.mw_free_base", value=502.9, status=FieldStatus.EDITED, note="proposal table 1", by="u")
    flagged, notes = check_structure(wrong, by="system")
    assert flagged.questions and "salt form" in notes[0]


def test_pubchem_answer_is_stored_and_quoted_verbatim(tmp_path):
    body = json.dumps({"PropertyTable": {"Properties": [{"CID": 9887712, "MolecularFormula": "C21H25ClO6",
                                                         "MolecularWeight": "408.9", "IsomericSMILES": DAPA_SMILES,
                                                         "InChIKey": "JVHXJTBJCFBINQ-ADAARDCZSA-N",
                                                         "IUPACName": "x"}]}})
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=body))
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    library = DocumentLibrary(ws)

    def store(record):
        return library.add_text(record.text, "pubchem-dapagliflozin.txt", role="retrieved_record", by="system").content["sha256"]

    brief, _notes = resolve_identity(empty_brief("Dapagliflozin", by="u"), store_record=store, by="system",
                                    fetch=lambda name: fetch_pubchem(name, transport=transport))
    smiles = brief.get("drug.smiles")
    assert smiles.status is FieldStatus.RETRIEVED and smiles.value == DAPA_SMILES
    page = library.page_text(smiles.citations[0].doc_sha256, 1)
    assert smiles.citations[0].quote in page and '"CID": 9887712' in brief.get("drug.pubchem_cid").citations[0].quote
    assert brief.get("drug.mw_free_base").status is FieldStatus.COMPUTED


def test_pubchem_unreachable_is_a_note_not_a_failure():
    def boom(name):
        raise IdentityError("PubChem is not reachable from this host")

    brief, notes = resolve_identity(empty_brief("X", by="u"), store_record=lambda r: SHA, by="s", fetch=boom)
    assert "not reachable" in notes[0] and brief.get("drug.smiles").status is FieldStatus.MISSING


def test_library_stores_documents_once_and_searches_pages(tmp_path):
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    library = DocumentLibrary(ws)
    first = library.add(b"Objective\fThe client provides dissolution data in three media.", "proposal.txt",
                        role="proposal", by="u")
    again = library.add(b"Objective\fThe client provides dissolution data in three media.", "copy.txt", role="proposal", by="u")
    assert first == again and first.kind is ArtifactKind.DOCUMENT and first.content["n_pages"] == 2
    hits = library.search("dissolution media")
    assert hits[0].page == 2 and "three media" in hits[0].snippet
    assert library.page_text(first.content["sha256"], 2).startswith("The client")
    assert ProjectBrief.from_content(empty_brief("X", by="u").to_content()).drug_name == "X"
    # phase 6f: DOCUMENT content is written and read through DocumentRecord; the stored keys are unchanged
    from modeler_project.documents import document_record

    assert set(first.content) == {"name", "kind", "media_type", "size_bytes", "sha256", "pages_sha256", "n_pages", "role",
                                  "warnings", "note"}
    assert document_record(first).to_content() == first.content and document_record(first).n_pages == 2


P = "scenarios[0].food_state"
QUOTE = Citation(doc_sha256="c" * 64, page=1, quote="after an overnight fast")
MEAL = Citation(doc_sha256="d" * 64, page=1, quote="Standardised meals were served at 4 h and 10 h after dosing.")


def _drafted() -> ProjectBrief:
    return agent_set(empty_brief("Exampleamide", by="u1"), P, value="fasted", unit=None, citations=(QUOTE,),
                     status=FieldStatus.DRAFTED, confidence=None, by="code:start-reading")


def test_edit_field_citations_none_keeps_empty_clears_and_confirm_takes_them():
    b = _drafted()
    assert edit_field(b, P, value="fed", status=FieldStatus.EDITED, by="u1").get(P).citations == (QUOTE,)
    assert edit_field(b, P, value="fed", status=FieldStatus.EDITED, by="u1", citations=()).get(P).citations == ()
    assert edit_field(b, P, value="fed", status=FieldStatus.EDITED, by="u1", citations=(MEAL,)).get(P).citations == (MEAL,)
    kept = edit_field(b, P, status=FieldStatus.CONFIRMED, by="u1").get(P)
    assert (kept.value, kept.citations, kept.decision) == ("fasted", (QUOTE,), None)
    took = edit_field(b, P, status=FieldStatus.CONFIRMED, by="u1", citations=(MEAL,), decision="food:EX-01").get(P)
    assert (took.value, took.citations, took.decision) == ("fasted", (MEAL,), "food:EX-01")
    edited = edit_field(b, P, value="fed", status=FieldStatus.EDITED, by="u1", decision="food:EX-01")
    assert edited.get(P).decision == "food:EX-01"


def test_a_brief_saved_before_p6_keeps_its_bytes(tmp_path):
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    before = edit_field(_drafted(), "qoi.text", value="Does the tablet perform like the reference?",
                        status=FieldStatus.EDITED, by="u1")
    v1 = save_brief(ws, before, actor="u1", reason="saved before P6")
    assert '"decision"' not in json.dumps(v1.content)                       # a None decision dumps no key
    again = save_brief(ws, ProjectBrief.from_content(v1.content), actor="u1", reason="saved again")
    assert (again.version, again.sha256) == (v1.version, v1.sha256)         # commit's no-op still holds
    assert FieldRecord.model_validate({"value": "fed", "status": "EDITED"}).decision is None


def test_agent_set_keeps_studies_for_code():
    b = empty_brief("Exampleamide", by="u1")
    for writer in ("agent:A1", "code:start-reading", "u1"):
        with pytest.raises(EditError, match=r"scenarios\[0\]\.studies: kept by code from the Data room"):
            agent_set(b, "scenarios[0].studies", value=["EX-01"], unit=None, citations=(),
                      status=FieldStatus.DRAFTED, confidence=None, by=writer)
    kept = agent_set(b, "scenarios[0].studies", value=["EX-01"], unit=None, citations=(),
                     status=FieldStatus.DRAFTED, confidence=None, by="code:data-room")
    assert kept.get("scenarios[0].studies").value == ["EX-01"]


def test_edit_field_refuses_studies_whoever_writes():
    """The note §3.1: a person's change never writes a code-kept sub-field, even under the room's own writer id (only
    `agent_set` by that writer does)."""
    b = agent_set(empty_brief("Exampleamide", by="u1"), "scenarios[0].studies", value=["EX-01"], unit=None, citations=(),
                  status=FieldStatus.DRAFTED, confidence=None, by="code:data-room")
    for by in ("u1", "code:data-room"):
        for status, value in ((FieldStatus.EDITED, ["EX-02"]), (FieldStatus.CONFIRMED, None), (FieldStatus.MISSING, None)):
            with pytest.raises(EditError, match=r"scenarios\[0\]\.studies: kept by code from the Data room"):
                edit_field(b, "scenarios[0].studies", value=value, status=status, by=by)


METFORMIN_HCL_SMILES = "CN(C)C(=N)N=C(N)N.Cl"


def test_the_free_base_molecular_weight_never_takes_the_salts():
    """T25 (T3-M6): PubChem's record of metformin hydrochloride gave the CPF's MW (free base) 165.62, the salt's."""
    identity = from_smiles(METFORMIN_HCL_SMILES)
    assert abs(identity.mw - 129.16) < 0.01 and abs(identity.salt_mw - 165.62) < 0.01
    assert identity.formula == "C4H11N5" and identity.halogens["Cl"] == 0 and identity.counterions == ("Cl",)
    brief = edit_field(empty_brief("Metformin hydrochloride", by="u"), "drug.smiles", value=METFORMIN_HCL_SMILES,
                       status=FieldStatus.EDITED, note="PubChem", by="u")
    computed, _ = check_structure(brief, by="system")
    assert abs(computed.value("drug.mw_free_base") - 129.16) < 0.01
    assert abs(computed.value("drug.mw_salt") - 165.62) < 0.01
    # an agent's "free base" MW that is the salt's moves to the salt's field; the base's comes from the structure
    agent = agent_set(edit_field(empty_brief("Metformin", by="u"), "drug.smiles", value="CN(C)C(=N)N=C(N)N",
                                 status=FieldStatus.EDITED, note="label", by="u"),
                      "drug.mw_free_base", value=165.62, unit="g/mol", citations=_cite(), status=FieldStatus.EXTRACTED,
                      confidence="B", by="a")
    fixed, notes = check_structure(agent, by="system")
    assert abs(fixed.value("drug.mw_free_base") - 129.16) < 0.01 and fixed.value("drug.mw_salt") == 165.62
    assert "hydrochloride" in notes[0] or "HCl" in notes[0]
    # a person's value is never overwritten: asked about instead
    person = edit_field(agent, "drug.mw_free_base", value=165.62, status=FieldStatus.EDITED, note="table 1", by="u")
    asked, _ = check_structure(person, by="system")
    assert asked.value("drug.mw_free_base") == 165.62 and asked.questions


def test_a_sodium_salt_is_read_as_its_free_acid_and_a_large_counterion_is_not_guessed():
    """T25 review: a sodium salt's parent is neutralised; a pamoate's two fragments are asked about."""
    identity = from_smiles("O=C([O-])Cc1ccccc1Nc1c(Cl)cccc1Cl.[Na+]")
    assert identity.formula == "C14H11Cl2NO2" and abs(identity.mw - 296.15) < 0.01 and not identity.ambiguous
    pamoate = "CN1CCN(CC1)C(=N)c1ccccc1.OC(=O)c1cc2ccccc2c(Cc2c(O)c(C(O)=O)cc3ccccc23)c1O"
    assert from_smiles(pamoate).ambiguous
    brief = edit_field(empty_brief("X pamoate", by="u"), "drug.smiles", value=pamoate, status=FieldStatus.EDITED, note="x", by="u")
    asked, _ = check_structure(brief, by="system")
    assert asked.value("drug.mw_free_base") is None and asked.questions


def test_an_agents_cited_salt_mw_is_kept_as_the_salts_with_its_citation():
    brief = edit_field(empty_brief("Metformin hydrochloride", by="u"), "drug.smiles", value=METFORMIN_HCL_SMILES,
                       status=FieldStatus.EDITED, note="PubChem", by="u")
    brief = agent_set(brief, "drug.mw_free_base", value=165.62, unit="g/mol", citations=_cite("MW 165.62 (HCl)"),
                      status=FieldStatus.EXTRACTED, confidence="B", by="a")
    fixed, _ = check_structure(brief, by="system")
    assert abs(fixed.value("drug.mw_free_base") - 129.16) < 0.01
    assert fixed.value("drug.mw_salt") == 165.62 and fixed.get("drug.mw_salt").citations[0].quote == "MW 165.62 (HCl)"
