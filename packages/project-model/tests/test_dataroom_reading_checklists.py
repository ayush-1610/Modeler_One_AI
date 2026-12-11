"""T75 and T88: what a complete reading of each document type gives (spec §5.3): versioned, UNVERIFIED checklists in
the room's own vocabulary, covering every fact the validation projects' value keys hold (T75: the clinical and compound
types; T88: every other type of projects 1-5's deliveries)."""

from __future__ import annotations

import hashlib
import json
import re
from functools import cache
from importlib import resources
from pathlib import Path
from typing import get_args

import pytest

from modeler_intake.room import is_junk, read_file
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
CONTENT_SHA256 = {"0.1": "0ea9fd3ebe71e091621e8f66e6fc2e337a0c91a661ff8b306cd2a1aa273fba62",     # owner approved 2026-12-11
                  "0.2": "b30aa2521c04b9b228f83545cae616d706b657a321902b742090bbde68dbb906"}     # T88, for the owner's approval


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
    assert got.version == "0.2"
    assert set(got.by_type) == set(get_args(DocType)) - {"other"}        # every type a file can be given (T88)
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


@pytest.mark.req("T88")
def test_a_synopsis_code_cannot_tell_apart_is_asked_both_lists_once() -> None:
    """T74 types a bare "synopsis" as both: each id once, the CSR synopsis's first, required when either requires it."""
    got = checklists()
    csr = {i.id: i for i in got.by_type["csr_synopsis"].items}
    protocol = {i.id: i for i in got.by_type["protocol_synopsis"].items}
    both = got.for_types(("csr_synopsis", "protocol_synopsis"))
    assert [i.id for i in both] == [*csr, *(i for i in protocol if i not in csr)]
    merged = {i.id: i for i in both}
    assert not csr["treatment-codes"].required and protocol["treatment-codes"].required
    assert merged["treatment-codes"].required                              # the protocol requires what the CSR asks
    assert merged["lloq"].required and not protocol["lloq"].required       # and the other way round
    assert set(merged["dose"].labels) == {*csr["dose"].labels, *protocol["dose"].labels}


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


# ---- T88: every document type of projects 1-5, and every fact of their value keys -----------------------------------

PROJECTS_1_TO_5 = ("01-metformin-vbe", "02-dapagliflozin-food", "03-midazolam-ddi", "04-voriconazole-pgx",
                   "05-digoxin-renal")

# The required items of each type T88 adds, by field (set 0.2, for the owner's approval)
REQUIRED_0_2 = {
    "protocol_synopsis": {"study.id", "study.design", "study.treatment_code", "study.dose", "study.fasting",
                          "study.meal_times", "study.n_planned"},
    "drug_product_composition": {"product.name", "product.strength", "table:composition"},
    "dissolution_report": {"product.name", "product.batch", "dissolution.apparatus", "dissolution.speed",
                           "dissolution.volume", "dissolution.medium", "table:dissolution"},
    "nca_output": {"study.id", "table:pk_parameters"},
    "concentration_listing": {"study.id", "table:concentrations"},
    "demographics_listing": {"study.id", "table:demographics"},
    "literature": {"product.name"},
    "proposal": {"question.text", "question.approach", "question.regulator", "product.name"},
    "cover_email": set(),
}

# A value key's entry -> the fields a reading gives it in, as alternatives: the entry is covered when every field of one
# alternative is asked of the files it comes from.
Alternatives = tuple[tuple[str, ...], ...]
QUESTION_READ: dict[str, Alternatives] = {
    "products": (("product.name", "product.role"),), "regulator": (("question.regulator",),),
    "approach": (("question.approach",),),
    "application_choice": (("question.text", "question.context_of_use"),)}     # the room reads it from these words
STUDY_READ: dict[str, Alternatives] = {
    "id": (("study.id",),), "design": (("study.design",),), "food": (("study.fasting",),),
    "route": (("study.route",),), "route_rows": (("study.route",),),
    "arms": (("study.treatment_code",),), "arm_spellings": (("study.treatment_code",),),
    "treatment_codes": (("study.treatment_code",),), "arm_food": (("study.treatment_code", "study.fasting", "study.fed"),),
    "dose_card": (("study.dose", "study.route", "study.regimen", "substance.dose_basis"),),
    "meals": (("study.meal_times", "study.fed", "study.meal_composition", "study.water"),),
    "statistical_set": (("study.statistical_set",),), "excluded": (("study.excluded_subjects", "study.withdrawals"),),
    # 1006 (project 2): the CSR's deviation PD-02 and the protocol's 90 % meal rule
    "out_of_statistics": (("study.excluded_subjects", "study.deviations", "study.analysis_rules"),),
    "deviations": (("study.deviations",),), "genotype_groups": (("study.groups",),),
    "analyte": (("study.analyte",),), "matrix": (("study.matrix",),),
    "lloq_ng_ml": (("study.lloq",),), "lloq_as_written": (("study.lloq",),),
    "be_csr": (("study.be_result",),), "ddi_ratios_csr": (("study.be_result",),),
    "itraconazole_trough_mean_ng_ml": (("table:pk_parameters",),),
    "demographics": (("table:demographics",),),
    # what the concentration table's description holds: its periods, markers, units, times and gaps
    **{name: (("table:concentrations",),) for name in ("periods", "blq_written", "blq_token", "time_unit", "occasions",
                                                         "missing_samples", "predose_actual_times", "visit_column")},
}
# a count no document of the study states (SKP-VRC-202 has no CSR) is counted from its concentration table
SETS_READ: dict[str, Alternatives] = {"dosed": (("study.n_dosed",), ("table:concentrations",)),
                                      "completed": (("study.n_completed",), ("table:concentrations",)),
                                      "client_statistical": (("study.statistical_set",),)}
DISSOLUTION_READ: dict[str, Alternatives] = {
    "profiles": (("table:dissolution",),), "layout": (("table:dissolution",),), "means": (("table:dissolution",),),
    "f2": (("dissolution.f2",),), "medium_by_convention": (("dissolution.medium",),),
    "volumes_ml": (("dissolution.volume",),),
    "apparatus": (("dissolution.apparatus", "dissolution.speed", "dissolution.volume"),),
    "usp_q65_at_60_min": (("dissolution.acceptance",),)}

# Entries that are not read from a file: the room computes them from what was read, decides them, or notes them
ROOM_COMPUTES = {"be_by_code", "be_csr_reproduced_within_pp", "nca_reproduction", "fed_fasted_by_construction",
                 "be_with_1006_kept", "tmax_shift_median_h", "pk_by_code", "exposures_by_code", "auc_extrapolated_flags",
                 "ddi_ratios_by_nca_true", "flags", "carry_over", "exclusion_flags", "bioavailability_by_code",
                 "ratios_by_code", "cl_f_vs_crcl", "blq_after_dose", "demographics_em", "very_rapid_at_15_min",
                 "release_input", "release", "weibull_fit_of_means", "modeling", "auc"}
ROOM_DECIDES = {"analysis_set_choice", "population_decision", "room_plan", "send_blocked", "application_to_choose"}
NOTES = {"note", "why", "arms_note", "sets_note", "be_note", "ddi_note", "excluded_note", "flags_note", "carry_over_note",
         "route_rows_note", "send_blocked_note", "genotype_in_room", "be_by_code_room", "application_note",
         "application_why", "products_note", "fu_note"}
NOT_READ = ROOM_COMPUTES | ROOM_DECIDES | NOTES
# Entries read only from a file no checklist applies to (typed "other": the open pass reads it, a person types it)
OPEN_PASS = {"treatment_from_dosing": "ex.xpt",                                   # SDTM dosing records
             "phenotype_typo": "CYP2C19 genotyping results SKP-VRC-201 202.xlsx"}
# Where each section of the value key is read: the files of these types
SECTION_TYPES = {"question": {"proposal", "cover_email"}, "dissolution": {"dissolution_report"},
                 "solubility": {"drug_substance_summary"}, "substance": {"drug_substance_summary"}}


def _delivery(project: str) -> list[Path]:
    root = PROJECTS / project / "client-delivery"
    return sorted(f for f in root.rglob("*") if f.is_file() and not is_junk(str(f)))


@cache
def _file_types(path: Path) -> tuple[DocType, ...]:
    doc = read_file(path.name, path.read_bytes()).document
    return doc_types(doc, name=path.name).types if doc is not None else ("other",)


def _asked(files: list[Path]) -> set[str]:
    return {i.field for f in files for i in checklists().for_types(_file_types(f))}


def _of_types(files: list[Path], types: set[str]) -> list[Path]:
    return [f for f in files if set(_file_types(f)) & types]


def _key(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", text.lower())


def _study_files(project: str, study_id: str) -> list[Path]:
    """The files a study's facts come from: those whose name names it, and those that name no study (pooled datasets,
    the substance summary, the proposal)."""
    ids = [_key(s["id"]) for s in _expected(project)["studies"]]
    return [f for f in _delivery(project) if _key(study_id) in _key(f.name) or not any(i in _key(f.name) for i in ids)]


def _uncovered(entries: dict, read: dict[str, Alternatives], asked: set[str], where: str) -> list[str]:
    missing = []
    for name, value in entries.items():
        assert name in read or name in NOT_READ, f"{where}.{name}: say how it is read (or that the room computes it)"
        if value is None:                                       # the key holds no value (SKP-VRC-202 has no CSR)
            continue
        if name in read and not any(set(alternative) <= asked for alternative in read[name]):
            missing.append(f"{where}.{name}")
    return missing


@pytest.mark.req("T88")
def test_every_type_of_projects_1_to_5_has_a_checklist() -> None:
    got = checklists()
    for project in PROJECTS_1_TO_5:
        files = _delivery(project)
        assert len(files) == _expected(project)["files"]["count"], project
        for f in files:
            types = _file_types(f)
            assert all(t in got.by_type for t in types) or types == ("other",), (project, f.name, types)
            if types != ("other",):
                assert got.for_types(types), (project, f.name)


@pytest.mark.req("T88")
def test_required_items_of_the_new_types() -> None:
    got = checklists()
    for doc_type, required in REQUIRED_0_2.items():
        items = got.by_type[doc_type].items
        assert {i.field for i in items if i.required} == required, doc_type
    protocol, synopsis = got.by_type["protocol"].items, got.by_type["protocol_synopsis"].items
    assert protocol == synopsis                                     # the full protocol is asked what its synopsis is


@pytest.mark.req("T88")
@pytest.mark.parametrize("project", PROJECTS_1_TO_5)
def test_projects_1_to_5_expected_facts_are_covered(project: str) -> None:
    """Every fact of the value key's question, studies, dissolution, solubility and substance has an item in the
    checklist of a file it comes from; an entry the room computes, decides or notes is named as such."""
    expected = _expected(project)
    files = _delivery(project)
    section = {name: _asked(_of_types(files, types)) for name, types in SECTION_TYPES.items()}
    missing = _uncovered(expected["question"], QUESTION_READ, section["question"], "question")

    dissolution = expected["dissolution"]
    if dissolution["profiles"] == 0:                                # project 3: a syrup and an injection, no test
        assert not _of_types(files, SECTION_TYPES["dissolution"])
    else:
        missing += _uncovered(dissolution, DISSOLUTION_READ, section["dissolution"], "dissolution")

    for row in expected["solubility"]:
        assert set(row) - NOTES <= {"medium", "mg_ml", "ph", "final_ph"}, row
    if expected["solubility"] and "substance.solubility" not in section["solubility"]:
        missing.append("solubility")
    more = expected.get("substance_more", {})
    for name in {*expected["substance"], *more} - NOTES - {"iv_literature"}:
        if SUBSTANCE_FIELDS[name] not in section["substance"]:
            missing.append(f"substance.{name}")
    for name in more.get("iv_literature", {}):
        if IV_LITERATURE_FIELDS[name] not in section["substance"]:
            missing.append(f"substance.iv_literature.{name}")

    others = {f.name for f in files if _file_types(f) == ("other",)}
    for study in expected["studies"]:
        asked = _asked(_study_files(project, study["id"]))
        where = f"studies[{study['id']}]"
        for name in set(study) & set(OPEN_PASS):
            assert OPEN_PASS[name] in others, (where, name)         # still a file no checklist applies to
        missing += _uncovered({k: v for k, v in study.items() if k not in OPEN_PASS and k != "sets"}, STUDY_READ,
                              asked, where)
        missing += _uncovered(study["sets"], SETS_READ, asked, f"{where}.sets")
    assert not missing
