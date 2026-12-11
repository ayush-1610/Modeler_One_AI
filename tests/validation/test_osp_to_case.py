"""FS-05: OSP library snapshots become tier-1 re-fit cases (validation/benchmark/osp_to_case.py). Reads the golden
snapshots (services/engine-worker/golden/fixtures/, never edited); no engine, no AI model. A converted case must
validate, its answer/ must hold only values the snapshot itself marks as fitted, and no such value may appear outside
answer/ (case.yaml, criteria.yaml, data/)."""

from __future__ import annotations

import csv
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "validation" / "benchmark"
GOLDEN = ROOT / "services" / "engine-worker" / "golden" / "fixtures"
CASES = ROOT / "docs" / "research" / "fitting-patterns" / "cases"
pytestmark = pytest.mark.req("FS-05")

sys.path.insert(0, str(BENCH))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, BENCH / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


vc = _load("validate_case")
otc = _load("osp_to_case")


@pytest.fixture(scope="module")
def clarithromycin(tmp_path_factory):
    """The snapshot-only conversion (no evaluation report): the rules that read the snapshot alone."""
    out = tmp_path_factory.mktemp("cases")
    case_dir = otc.convert(GOLDEN / "Clarithromycin-Model.json", "T199-clarithromycin-test", out, reports=None)
    return case_dir


def _snapshot_values(snapshot: Path) -> dict[tuple[str, ...], dict]:
    """Every parameter-like entry of the snapshot's building blocks and simulations, by its location."""
    data = json.loads(snapshot.read_text(encoding="utf-8"))
    return {tuple(loc): entry for loc, entry in otc.iter_parameters(data)}


def _dataset(case_dir: Path, study: dict) -> str:
    """The observed dataset a study was built from: the dataset column of its CSV."""
    with (case_dir / "data" / f"{study['id']}.csv").open(encoding="utf-8") as fh:
        return next(csv.DictReader(fh))["dataset"]


def test_converted_case_validates(clarithromycin):
    problems, frozen = vc.validate(clarithromycin)
    assert problems == []
    assert frozen is False  # criteria are proposed, never frozen by the converter


def test_snapshot_copied_unedited(clarithromycin):
    src = GOLDEN / "Clarithromycin-Model.json"
    assert (clarithromycin / "sources" / src.name).read_bytes() == src.read_bytes()
    line = (clarithromycin / "sources" / "SOURCES.md").read_text(encoding="utf-8")
    assert "90e9e333d213dadc9dd55a4ca54a32fc2baf2c92" in line


def test_answer_holds_only_snapshot_sourced_fitted_values(clarithromycin):
    answer = yaml.safe_load((clarithromycin / "answer" / "fitted_parameters.yaml").read_text(encoding="utf-8"))
    snap = _snapshot_values(GOLDEN / "Clarithromycin-Model.json")
    assert answer["status"] == "UNVERIFIED"
    assert answer["fitted"], "the Clarithromycin snapshot marks kcat (CYP3A4) and the intestinal permeability as fitted"
    for item in answer["fitted"]:
        entry = snap[tuple(item["location"])]
        assert entry.get("Value", entry.get("Pka")) == item["value"]
        assert entry.get("Unit") == item.get("unit")
        assert entry["ValueOrigin"] == item["value_origin"]
        assert otc.fitted_evidence(entry) is not None
    names = {item["location"][-1] for item in answer["fitted"]}
    assert {"kcat", "Specific intestinal permeability (transcellular)"} <= names
    # a process the library names "fitted" whose parameters carry no value origin: listed, never asserted as fitted
    cands = answer["not_determinable"]
    assert any("KidneyClearance" in " ".join(c["location"]) for c in cands)
    for c in cands:
        assert "ValueOrigin" not in snap[tuple(c["location"])] or snap[tuple(c["location"])]["ValueOrigin"].get(
            "Source"
        ) in (None, "Unknown")


def test_no_blinded_value_outside_answer(clarithromycin):
    answer = yaml.safe_load((clarithromycin / "answer" / "fitted_parameters.yaml").read_text(encoding="utf-8"))
    blinded = {repr(i["value"]) for i in answer["fitted"] + answer["not_determinable"] if i["value"] is not None}
    case = yaml.safe_load((clarithromycin / "case.yaml").read_text(encoding="utf-8"))
    given = {m["value"] for m in case["model_inputs"]}
    assert not blinded & given
    for path in (clarithromycin / "case.yaml", clarithromycin / "criteria.yaml"):
        tokens = set(re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?(?![\w.])", path.read_text(encoding="utf-8")))
        for v in blinded:
            assert v not in tokens, f"{v} from answer/ appears in {path.name}"
    # data/ holds exactly the snapshot's observed values, nothing else
    snap = json.loads((GOLDEN / "Clarithromycin-Model.json").read_text(encoding="utf-8"))
    observed = {od["Name"]: od for od in snap["ObservedData"]}
    for f in sorted((clarithromycin / "data").glob("*.csv")):
        rows = list(csv.DictReader(f.open(encoding="utf-8")))
        od = observed[rows[0]["dataset"]]
        assert [float(r["value"]) for r in rows] == od["Columns"][0]["Values"]
        assert [float(r["time"]) for r in rows] == od["BaseGrid"]["Values"]


def test_case_record_marks_tier_origin_and_scenarios(clarithromycin):
    case = yaml.safe_load((clarithromycin / "case.yaml").read_text(encoding="utf-8"))
    assert case["tier"] == 1 and case["origin"] == "published"
    assert case["extraction"]["status"] == "UNVERIFIED"
    # FS-08 table (re-tagged 3b2a32c): Clarithromycin DDI-inhibition p, nonlinear p
    assert set(case["scenarios"]) == {"DDI-inhibition", "nonlinear"}
    # no PI block in this snapshot: the library's fitting datasets are not determinable
    roles = case["evidence_roles"]
    assert roles["development"] == [] and roles["evaluation"] == []
    assert len(roles["not_determinable"]) == len(case["studies"])


def test_pi_blocks_give_development_roles(tmp_path):
    case_dir = otc.convert(GOLDEN / "Raltegravir-Model.json", "T198-raltegravir-test", tmp_path, reports=None)
    assert vc.validate(case_dir)[0] == []
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    snap = json.loads((GOLDEN / "Raltegravir-Model.json").read_text(encoding="utf-8"))
    mapped = {m["ObservedData"] for p in snap["ParameterIdentifications"] for m in p["OutputMappings"]}
    names = {s["id"]: s for s in case["studies"]}
    dev = {_dataset(case_dir, names[sid]) for sid in case["evidence_roles"]["development"]}
    assert dev == mapped
    # the PI's name says clearance was fixed to the result of "PI 1", which the snapshot does not hold: the
    # remaining datasets are not called evaluation
    assert case["evidence_roles"]["evaluation"] == []


def test_multi_compound_snapshot_needs_roles(tmp_path):
    with pytest.raises(ValueError, match="roles"):
        otc.convert(GOLDEN / "Voriconazole-Model.json", "T197-voriconazole-test", tmp_path)


@pytest.mark.parametrize("case_dir", sorted(CASES.glob("T1*")), ids=lambda p: p.name)
def test_committed_tier1_cases_validate(case_dir):
    problems, _ = vc.validate(case_dir)
    assert problems == []
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    assert case["tier"] == 1 and case["extraction"]["status"] == "UNVERIFIED"
    answer = yaml.safe_load((case_dir / "answer" / "fitted_parameters.yaml").read_text(encoding="utf-8"))
    assert answer["status"] == "UNVERIFIED"
    # the committed snapshot is the golden one, unedited
    snapshot = case_dir / "sources" / answer["snapshot"]
    assert snapshot.read_bytes() == (GOLDEN / answer["snapshot"]).read_bytes()
    # no fitted value is given as a model input, or written as a number in case.yaml / criteria.yaml
    fitted = [i["value"] for i in answer["fitted"]]
    assert not {float(v) for v in fitted} & {float(m["value"]) for m in case["model_inputs"]}
    for name in ("case.yaml", "criteria.yaml"):
        tokens = set(re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?(?![\w.])", (case_dir / name).read_text(encoding="utf-8")))
        assert not {repr(v) for v in fitted} & tokens, name


def test_at_least_three_tier1_cases_committed():
    assert len(sorted(CASES.glob("T1*"))) >= 3


def test_tier1_id_requires_tier_1(tmp_path):
    case_dir = otc.convert(GOLDEN / "Clarithromycin-Model.json", "T196-clarithromycin-test", tmp_path)
    case = yaml.safe_load((case_dir / "case.yaml").read_text(encoding="utf-8"))
    case["tier"] = 2
    (case_dir / "case.yaml").write_text(yaml.safe_dump(case, sort_keys=False, allow_unicode=True), encoding="utf-8")
    assert any("tier 1" in p for p in vc.validate(case_dir)[0])


def test_existing_or_frozen_case_is_never_overwritten_silently(tmp_path):
    case_dir = otc.convert(GOLDEN / "Clarithromycin-Model.json", "T195-clarithromycin-test", tmp_path)
    with pytest.raises(FileExistsError, match="exists"):
        otc.convert(GOLDEN / "Clarithromycin-Model.json", "T195-clarithromycin-test", tmp_path)
    otc.convert(GOLDEN / "Clarithromycin-Model.json", "T195-clarithromycin-test", tmp_path, overwrite=True)
    (case_dir / "criteria.lock").write_text("sha256: x\n", encoding="utf-8")
    with pytest.raises(FileExistsError, match="frozen"):
        otc.convert(GOLDEN / "Clarithromycin-Model.json", "T195-clarithromycin-test", tmp_path, overwrite=True)
    assert (case_dir / "criteria.lock").is_file()


def test_fit_words_without_pi_origin_are_not_called_fitted():
    entry = {"Name": "Km", "Value": 3.0, "ValueOrigin": {"Source": "Publication", "Description": "not fitted"}}
    assert otc.fitted_evidence(entry) is None
    snap = {"Compounds": [{"Name": "X", "Parameters": [entry]}]}
    fitted, undetermined, inputs = otc.classify(snap)
    assert fitted == [] and inputs == [] and len(undetermined) == 1


def test_sibling_parameters_with_one_label_stay_apart():
    proc = {"InternalName": "P", "Molecule": "CYP3A4", "DataSource": "x",
            "Parameters": [{"Name": "kcat", "Value": 1.5, "ValueOrigin": {"Source": "ParameterIdentification"}}]}
    proc2 = json.loads(json.dumps(proc))
    proc2["Parameters"][0]["Value"] = 2.5
    fitted, _, _ = otc.classify({"Compounds": [{"Name": "X", "Processes": [proc, proc2]}]})
    assert sorted(f["value"] for f in fitted) == [1.5, 2.5]


def test_no_fitted_values_means_no_evaluation_role():
    assert otc._pi_trace([], {"PI 1"}) is False


# ---- FS-05 follow-up: the OSP evaluation report (validation/benchmark/osp_reports/<Model>/)

REPORTS = BENCH / "osp_reports"


@pytest.fixture(scope="module")
def clarithromycin_with_report(tmp_path_factory):
    return otc.convert(GOLDEN / "Clarithromycin-Model.json", "T194-clarithromycin-test", tmp_path_factory.mktemp("rep"))


def test_report_sources_are_copied_unedited_with_url_and_commit(clarithromycin_with_report):
    dest = clarithromycin_with_report / "sources" / "evaluation_report"
    src = REPORTS / "Clarithromycin" / "repo"
    files = sorted(p.relative_to(src) for p in src.rglob("*") if p.is_file())
    assert files and all((dest / f).read_bytes() == (src / f).read_bytes() for f in files)
    source = (dest / "SOURCE.md").read_text(encoding="utf-8")
    assert "github.com/Open-Systems-Pharmacology/Clarithromycin-Model" in source
    assert "90e9e333d213dadc9dd55a4ca54a32fc2baf2c92" in source


def test_report_resolves_fitted_items_and_cites_each(clarithromycin_with_report):
    answer = yaml.safe_load((clarithromycin_with_report / "answer" / "fitted_parameters.yaml").read_text(encoding="utf-8"))
    by_name = {f["location"][-1]: f for f in answer["fitted"]}
    # kinact and K_kinact_half were not determinable from the snapshot; the report's final PI table names them
    for name in ("kinact", "K_kinact_half"):
        assert by_name[name]["evidence"] == "evaluation report" and "§2.3.4" in by_name[name]["report"]["ref"]
    assert all(f["report"]["ref"] for f in answer["fitted"])
    # the renal 'Plasma clearance' stays open: the report names the derived specific clearance, not this parameter
    assert [u["location"][-1] for u in answer["not_determinable"]] == ["Plasma clearance"]
    assert answer["evaluation_report"]["fitted_not_in_snapshot"][0]["report_value"] == "0.87 1/min"
    not_fitted = {n["location"][-1] for n in answer["evaluation_report"]["not_fitted_per_report"]}
    assert "Body weight" in not_fitted and "kinact" not in not_fitted


def test_report_roles_split_fitting_and_evaluation(clarithromycin_with_report):
    case = yaml.safe_load((clarithromycin_with_report / "case.yaml").read_text(encoding="utf-8"))
    names = {s["id"]: _dataset(clarithromycin_with_report, s) for s in case["studies"]}
    dev = {names[s] for s in case["evidence_roles"]["development"]}
    ev = {names[s] for s in case["evidence_roles"]["evaluation"]}
    assert dev == {"Chu 1991, 250 mg iv", "Chu 1993, 250 mg po", "Chu 1993, 250 mg po MD", "Chu 1993, 500 mg po",
                   "Chu 1993, 500 mg po MD"}
    assert "Chu 1992, 1200 mg po" in ev and "Abduljalil 2009, 500 mg po MD" in ev and not dev & ev


def test_report_evaluation_never_overrides_the_snapshots_own_fit():
    roles, basis = otc.report_roles({"roles": [{"match": "^A", "role": "evaluation", "ref": "r"}]},
                                    {"A1": "S001", "B1": "S002", "C1": "S003"}, {"A1", "B1"})
    assert roles == {"S001": "not_determinable", "S002": "development", "S003": "not_determinable"}
    assert "snapshot" in basis[0]["basis"] and "report" in basis[0]["basis"]


def test_curation_with_unknown_snapshot_location_is_refused():
    snap = json.loads((GOLDEN / "Clarithromycin-Model.json").read_text(encoding="utf-8"))
    fitted, und, _ = otc.classify(snap)
    cur = {"model": "X", "repository": "r", "commit": "c", "commit_basis": "b",
           "fitted": [{"parameter": "p", "snapshot": ["Compounds", "Clarithromycin", "nope"], "ref": "r"}]}
    with pytest.raises(ValueError, match="no parameter"):
        otc.apply_report(cur, snap, fitted, und)


@pytest.mark.parametrize("model", ["Clarithromycin", "Digoxin", "Raltegravir", "Dapagliflozin", "Midazolam"])
def test_every_curation_ref_names_a_report_file_that_exists(model):
    cur = otc.load_report(model)
    content = REPORTS / model / "repo" / "Evaluation" / "Input" / "Content"
    refs = [i["ref"] for key in ("fitted", "not_fitted", "notes", "roles") for i in cur.get(key) or []]
    for ref in refs:
        named = re.findall(r"([A-Za-z0-9_.]+\.md)", ref)
        assert named, f"{model}: a ref without a report file: {ref}"
        assert all((content / n).is_file() for n in named), ref


def test_criteria_use_the_owners_pe_rule(clarithromycin_with_report):
    crit = yaml.safe_load((clarithromycin_with_report / "criteria.yaml").read_text(encoding="utf-8"))
    assert crit["exposure"] and all(
        e["pe_limit_pct"] == 10 and e["auc_ratio"] == [0.9, 1.1] and e["cmax_ratio"] == [0.9, 1.1] and "gmfe_max" not in e
        for e in crit["exposure"])
    assert vc.validate(clarithromycin_with_report)[0] == []


def test_pe_limit_must_match_the_ratio_bounds():
    import case_schema
    ok = {"study_id": "S1", "auc_ratio": (0.9, 1.1), "cmax_ratio": (0.9, 1.1), "pe_limit_pct": 10}
    case_schema.ExposureCriterion.model_validate(ok)
    with pytest.raises(ValueError, match="must be"):
        case_schema.ExposureCriterion.model_validate({**ok, "auc_ratio": (0.5, 2.0)})
    with pytest.raises(ValueError, match="profile criterion"):
        case_schema.ExposureCriterion.model_validate({"study_id": "S1", "auc_ratio": (0.9, 1.1), "cmax_ratio": (0.9, 1.1)})


def test_t103_is_the_hold_out():
    case = yaml.safe_load((CASES / "T103-raltegravir-formulation" / "case.yaml").read_text(encoding="utf-8"))
    assert case["split"] == "evaluation"
    others = [p for p in CASES.glob("T1*") if p.name != "T103-raltegravir-formulation"]
    assert all(yaml.safe_load((p / "case.yaml").read_text(encoding="utf-8"))["split"] == "development" for p in others)


@pytest.mark.parametrize("case_dir", sorted(CASES.glob("T1*")), ids=lambda p: p.name)
def test_committed_report_copies_equal_the_vendored_sources(case_dir):
    answer = yaml.safe_load((case_dir / "answer" / "fitted_parameters.yaml").read_text(encoding="utf-8"))
    src = REPORTS / answer["snapshot"].removesuffix("-Model.json") / "repo"
    dest = case_dir / "sources" / "evaluation_report"
    files = sorted(p.relative_to(src) for p in src.rglob("*") if p.is_file())
    assert files and all((dest / f).read_bytes() == (src / f).read_bytes() for f in files)


def test_report_added_simulation_override_lists_every_simulation(clarithromycin_with_report):
    answer = yaml.safe_load((clarithromycin_with_report / "answer" / "fitted_parameters.yaml").read_text(encoding="utf-8"))
    entry = next(f for f in answer["fitted"] if f["location"][-1] == "Clarithromycin|P (plasma->blood cells)")
    snap = json.loads((GOLDEN / "Clarithromycin-Model.json").read_text(encoding="utf-8"))
    carrying = {loc[1] for loc, e in otc.iter_parameters(snap)
                if loc[0] == "Simulations" and loc[-1] == entry["location"][-1] and e.get("Value") == entry["value"]}
    assert set(entry["simulations"]) == carrying
