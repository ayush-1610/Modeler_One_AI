"""T75: what a complete reading of each clinical and compound document type gives (spec §5.3): versioned, UNVERIFIED
checklists in the room's own vocabulary, covering every fact the validation projects' value keys hold."""

from __future__ import annotations

import hashlib
import json
from importlib import resources
from pathlib import Path
from typing import get_args

import pytest

from modeler_intake.room import read_file
from modeler_intake.room_specs import FIELDS, TableKind
from modeler_project.dataroom.doc_types import DocType, doc_types
from modeler_project.dataroom.reading_checklists import (
    PACKAGE,
    ChecklistError,
    ChecklistItem,
    ChecklistSet,
    checklists,
    load_checklists,
)

pytestmark = pytest.mark.req("T75")

PROJECTS = Path(__file__).resolve().parents[3] / "validation/projects"
PACKAGE_1 = PROJECTS / "01-metformin-vbe/client-delivery/HGL-MET-101 data package"
SYNOPSIS_1 = PACKAGE_1 / "Clinical/HGL-MET-101 CSR synopsis.pdf"
SUBSTANCE_1 = PACKAGE_1 / "CMC/Drug substance summary metformin hydrochloride.pdf"
SUBSTANCE_2_TO_5 = {
    "02-dapagliflozin-food": "LMR-DAP-104 food effect package/CMC/Drug substance and CMC summary dapagliflozin.pdf",
    "03-midazolam-ddi": "VTX clinical pharmacology CDISC transfer/m3/32-body-data/Drug substance summary midazolam.pdf",
    "04-voriconazole-pgx": "SKP-VRC-201 202 data transfer/CMC/Drug substance summary voriconazole.pdf",
    "05-digoxin-renal": "NRV-DGX renal programme/CMC/Drug substance summary digoxin.pdf"}

# The value key's names -> the room field a reading gives them in
SUBSTANCE_FIELDS = {"mw": "substance.mw", "mw_salt": "substance.mw", "mw_base": "substance.mw", "pka": "substance.pka",
                    "pka_type": "substance.pka", "logp": "substance.logp", "fu": "adme.fu", "bp_ratio": "adme.bp_ratio",
                    "fe_stated": "adme.excretion", "solid_form": "substance.solid_form",
                    "particle_size_um": "substance.particle_size", "caco2": "substance.permeability"}
IV_LITERATURE_FIELDS = {"cl_ml_min": "adme.cl", "vss_l": "adme.vd", "f": "adme.bioavailability"}
STUDY_FIELDS = {"id": ("study.id",), "design": ("study.design",), "route": ("study.route",), "food": ("study.fasting",),
                "arms": ("study.treatment_code",), "excluded": ("study.excluded_subjects", "study.withdrawals"),
                "lloq_ng_ml": ("study.lloq",), "analyte": ("study.analyte",), "matrix": ("study.matrix",),
                "be_csr": ("study.be_result",), "dose_card": ("study.dose",)}
SET_FIELDS = {"dosed": "study.n_dosed", "completed": "study.n_completed", "client_statistical": "study.statistical_set"}
# computed by the room from the data, never read from a file
STUDY_COMPUTED = {"be_by_code", "be_csr_reproduced_within_pp", "nca_reproduction"}

# The spec's CSR synopsis example (§5.3), required items, by field
SYNOPSIS_REQUIRED = {"study.id", "study.design", "study.periods", "study.n_planned", "study.n_dosed", "study.n_completed",
                     "study.withdrawals", "study.excluded_subjects", "study.statistical_set", "study.dose", "study.fasting",
                     "study.meal_times", "study.analyte", "study.matrix", "study.lloq", "study.be_result"}
SUBSTANCE_REQUIRED = {"substance.mw", "substance.salt", "substance.pka", "substance.logp", "substance.solubility"}

# The set's content, by version: a change to any checklist file must bump the version (README.md)
CONTENT_SHA256 = {"0.1": "0ea9fd3ebe71e091621e8f66e6fc2e337a0c91a661ff8b306cd2a1aa273fba62"}     # owner approved 2026-12-11


def _types(path: Path) -> tuple[DocType, ...]:
    doc = read_file(path.name, path.read_bytes()).document
    assert doc is not None
    return doc_types(doc, name=path.name).types


def _fields(path: Path) -> set[str]:
    return {i.field for i in checklists().for_types(_types(path))}


def _expected(project: str) -> dict:
    return json.loads((PROJECTS / project / "expected/expected.json").read_text(encoding="utf-8"))["dataroom"]


def test_every_item_field_is_in_the_room_vocabulary() -> None:
    tables = {f"table:{k}" for k in get_args(TableKind)}
    items = [i for c in checklists().by_type.values() for i in c.items]
    assert items
    for item in items:
        assert item.field in FIELDS or item.field in tables, item
        assert item.description.strip() and item.group.strip()
        assert (item.form == "table") == (item.table_kind is not None), item
        if item.field.startswith("table:"):
            assert item.table_kind == item.field.removeprefix("table:")


def test_set_is_unverified_and_versioned() -> None:
    got = checklists()
    assert got.status == "UNVERIFIED"
    assert got.version == "0.1"
    assert set(got.by_type) == {"csr_synopsis", "csr", "drug_substance_summary", "certificate_of_analysis",
                                "bioanalytical_report", "label"}
    assert checklists() is got                                              # cached


def test_content_change_bumps_version() -> None:
    folder = resources.files(PACKAGE)
    digest = hashlib.sha256()
    for name in sorted(p.name for p in folder.iterdir() if p.name.endswith(".yaml")):
        digest.update(name.encode() + b"\0" + folder.joinpath(name).read_bytes() + b"\0")
    assert CONTENT_SHA256.get(checklists().version) == digest.hexdigest(), (
        "a checklist file changed: bump set.yaml's version and record its content hash here")


def test_csr_synopsis_required_items_match_spec() -> None:
    items = checklists().by_type["csr_synopsis"].items
    assert {i.field for i in items if i.required} == SYNOPSIS_REQUIRED
    assert len([i for i in items if i.required]) == len(SYNOPSIS_REQUIRED)            # one required item per fact
    not_required = {i.field for i in items if not i.required}
    assert {"table:pk_parameters", "study.deviations"} <= not_required                  # the spec's "not required"
    assert {i.field for i in checklists().by_type["drug_substance_summary"].items if i.required} == SUBSTANCE_REQUIRED


def test_project_1_expected_facts_are_covered() -> None:
    expected = _expected("01-metformin-vbe")
    assert _types(SUBSTANCE_1) == ("drug_substance_summary",)
    substance = _fields(SUBSTANCE_1)
    for name in expected["substance"]:
        assert SUBSTANCE_FIELDS[name] in substance, name
    assert expected["solubility"] and "substance.solubility" in substance

    assert _types(SYNOPSIS_1) == ("csr_synopsis",)
    synopsis = _fields(SYNOPSIS_1)
    (study,) = expected["studies"]
    for name in set(study) - STUDY_COMPUTED:
        fields = SET_FIELDS.values() if name == "sets" else STUDY_FIELDS[name]
        assert set(fields) <= synopsis, name
    assert set(study["sets"]) <= set(SET_FIELDS)
    assert set(study["excluded"]) == {"014", "007"}         # a withdrawal and an exclusion: both have their item


@pytest.mark.parametrize("project", sorted(SUBSTANCE_2_TO_5))
def test_projects_2_to_5_substance_facts_are_covered(project: str) -> None:
    path = PROJECTS / project / "client-delivery" / SUBSTANCE_2_TO_5[project]
    assert _types(path) == ("drug_substance_summary",)
    fields = _fields(path)
    expected = _expected(project)
    names = {*expected["substance"], *expected.get("substance_more", {})} - {"fu_note", "iv_literature"}
    for name in names:
        assert SUBSTANCE_FIELDS[name] in fields, name
    for name in expected.get("substance_more", {}).get("iv_literature", {}):
        assert IV_LITERATURE_FIELDS[name] in fields, name


def test_for_types_deduplicates() -> None:
    got = checklists()
    both = got.for_types(("csr", "csr_synopsis"))
    ids = [i.id for i in both]
    assert len(ids) == len(set(ids))
    assert ids == [i.id for i in got.by_type["csr"].items]                 # the full report asks all the synopsis asks
    assert {i.id for i in got.by_type["csr_synopsis"].items} < set(ids)
    synopsis_first = [i.id for i in got.for_types(("csr_synopsis", "csr"))]
    assert synopsis_first == ids                                           # the same ids, each once, in the same order
    assert got.for_types(("other",)) == ()                                  # no checklist: the open pass only
    assert got.for_types(("csr_synopsis", "protocol_synopsis")) == got.by_type["csr_synopsis"].items


def test_an_item_in_two_types_is_required_when_either_requires_it() -> None:
    got = checklists()
    label = {i.id: i for i in got.by_type["label"].items}
    substance = {i.id: i for i in got.by_type["drug_substance_summary"].items}
    shared = sorted(set(label) & set(substance))
    assert "substance-mw" in shared and not label["substance-mw"].required and substance["substance-mw"].required
    merged = {i.id: i for i in got.for_types(("label", "drug_substance_summary"))}
    for item_id in shared:
        assert merged[item_id].required == (label[item_id].required or substance[item_id].required)
        assert set(merged[item_id].labels) == {*label[item_id].labels, *substance[item_id].labels}


def _write_set(folder: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")


SET = 'version: "9.9"\nstatus: UNVERIFIED\nfiles: [csr_synopsis, label]\n'
ITEM = ("  - id: {id}\n    field: {field}\n    description: {description}\n    required: true\n    form: {form}\n"
        "    group: study\n")


def _checklist(doc_type: str, *items: dict[str, str]) -> str:
    return f"doc_type: {doc_type}\nitems:\n" + "".join(
        ITEM.format(**{"id": "study-id", "field": "study.id", "description": "the study number", "form": "text", **i})
        for i in items)


@pytest.mark.parametrize("synopsis,label,problem", [
    (_checklist("csr_synopsis", {"field": "study.nothing"}), _checklist("label", {}), "vocabulary"),
    (_checklist("csr_synopsis", {"field": "table:nothing", "form": "table"}), _checklist("label", {}), "vocabulary"),
    (_checklist("csr_synopsis", {"form": "table"}), _checklist("label", {}), "table"),
    (_checklist("csr_synopsis", {"field": "table:demographics"}), _checklist("label", {}), "table"),
    (_checklist("csr_synopsis", {}, {}), _checklist("label", {}), "twice"),
    (_checklist("csr_synopsis", {}), _checklist("label", {"description": "another wording"}), "differently"),
    (_checklist("protocol", {}), _checklist("label", {}), "csr_synopsis"),
    (_checklist("csr_synopsis", {}).replace("group: study", "group: study\n    labels: LLOQ"), _checklist("label", {}),
     "labels a list"),
])
def test_a_broken_checklist_is_refused(tmp_path: Path, synopsis: str, label: str, problem: str) -> None:
    _write_set(tmp_path, {"set.yaml": SET, "csr_synopsis.yaml": synopsis, "label.yaml": label})
    with pytest.raises(ChecklistError, match=problem):
        load_checklists(tmp_path)


def test_a_checklist_the_set_does_not_list_is_refused(tmp_path: Path) -> None:
    _write_set(tmp_path, {"set.yaml": SET, "csr_synopsis.yaml": _checklist("csr_synopsis", {}),
                          "label.yaml": _checklist("label", {}), "protocol.yaml": _checklist("protocol", {})})
    with pytest.raises(ChecklistError, match="does not list"):
        load_checklists(tmp_path)


def test_the_shared_set_cannot_be_changed_in_place() -> None:
    with pytest.raises(TypeError):
        checklists().by_type["label"] = checklists().by_type["csr"]     # type: ignore[index]


def test_a_well_formed_set_loads(tmp_path: Path) -> None:
    _write_set(tmp_path, {"set.yaml": SET, "csr_synopsis.yaml": _checklist("csr_synopsis", {}),
                          "label.yaml": _checklist("label", {})})
    got = load_checklists(tmp_path)
    assert isinstance(got, ChecklistSet) and got.version == "9.9"
    assert got.for_types(("csr_synopsis", "label")) == (ChecklistItem(
        id="study-id", field="study.id", description="the study number", required=True, form="text", group="study"),)
