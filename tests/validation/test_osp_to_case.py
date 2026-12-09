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
    out = tmp_path_factory.mktemp("cases")
    case_dir = otc.convert(GOLDEN / "Clarithromycin-Model.json", "T199-clarithromycin-test", out)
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
    case_dir = otc.convert(GOLDEN / "Raltegravir-Model.json", "T198-raltegravir-test", tmp_path)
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
