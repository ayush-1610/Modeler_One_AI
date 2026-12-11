"""FS-02 batch 1: C101 / C102 rivaroxaban (Willmann 2014, PMID 23912563) extracted into benchmark case folders. Both
must validate; the paper is the owner's PDF unedited; every digitised CSV carries its axis calibration; arms with no
figure have no data file; the paper's fitted values appear only in answer/."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "validation" / "benchmark"
FS = ROOT / "docs" / "research" / "fitting-patterns"
CASES = FS / "cases"
PDF = "s40262-013-0090-5.pdf"
PDF_SHA256 = "eb0b96f8b9419078fc50581be37e8a74457ca81edde26b80f1c49e6eeb43d55b"
pytestmark = pytest.mark.req("FS-02")

spec = importlib.util.spec_from_file_location("validate_case", BENCH / "validate_case.py")
vc = importlib.util.module_from_spec(spec)
sys.modules["validate_case"] = vc
spec.loader.exec_module(vc)

SPLITS = {"C101-rivaroxaban-oral-base": "development", "C102-rivaroxaban-food-suspension": "evaluation"}
# values the paper says were fitted / optimised (answer/ only), as printed in the paper
FITTED = ("2.275", "4.74", "9.48", "4.9")
NO_DATA = {"C-oral-solution-5-10mg", "D-site-of-absorption", "E-food-tablet-2x5mg", "susp-10mg-fasted",
           "susp-20mg-fasted", "susp-20mg-fed"}


def _case(name):
    return yaml.safe_load((CASES / name / "case.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_case_validates_frozen_and_unverified(name):
    problems, frozen = vc.validate(CASES / name)
    assert problems == []
    assert frozen  # frozen on the owner's decision of 2026-12-11 (FS_TRACKER Decisions)
    case = _case(name)
    assert case["split"] == SPLITS[name] and case["tier"] == 2 and case["origin"] == "published"
    assert case["extraction"]["status"] == "UNVERIFIED"
    answer = yaml.safe_load((CASES / name / "answer" / "published_model.yaml").read_text(encoding="utf-8"))
    assert answer["status"] == "UNVERIFIED" and answer["case_id"] == name


ROLES = {  # owner decision 2026-12-11: fasted tablets and fed 10 mg = development; fed 20 mg = C102's evaluation arm
    "C101-rivaroxaban-oral-base": (
        {"B-iv-1mg", "C-oral-solution-5-10mg", "D-site-of-absorption", "tab-10mg-fasted", "tab-20mg-fasted"}, set()),
    "C102-rivaroxaban-food-suspension": (
        {"E-food-tablet-2x5mg", "tab-10mg-fed"}, {"tab-20mg-fed", "susp-10mg-fasted", "susp-20mg-fasted", "susp-20mg-fed"}),
}


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_owner_roles_and_pe_criteria(name):
    case = _case(name)
    dev, ev = ROLES[name]
    assert set(case["evidence_roles"]["development"]) == dev and set(case["evidence_roles"]["evaluation"]) == ev
    assert "IR/XR" not in case["scenarios"]
    crit = yaml.safe_load((CASES / name / "criteria.yaml").read_text(encoding="utf-8"))
    assert {e["study_id"] for e in crit["exposure"]} == {d["study_id"] for d in case["data"]}  # every arm with data
    for e in crit["exposure"]:
        assert e["pe_limit_pct"] == 10 and e["auc_ratio"] == [0.9, 1.1] and e["cmax_ratio"] == [0.9, 1.1]
        assert "gmfe_max" not in e


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_source_is_the_owners_pdf_unedited(name):
    data = (CASES / name / "sources" / PDF).read_bytes()
    assert hashlib.sha256(data).hexdigest() == PDF_SHA256
    assert data == (FS / "incoming" / "batch-03" / PDF).read_bytes()


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_every_csv_carries_figure_calibration_and_status(name):
    case = _case(name)
    for d in case["data"]:
        assert d["origin"] == "digitized" and d["ref"]["figure"] and d["ref"]["page"]
        text = (CASES / name / "data" / d["file"]).read_text(encoding="utf-8")
        comments = [line for line in text.splitlines() if line.startswith("#")]
        assert any("digitised, UNVERIFIED" in line for line in comments)
        assert any(line.startswith("# calibration main: x linear") for line in comments)
        assert any(line.startswith("# calibration inset: x linear") and " y log " in line for line in comments)
        rows = list(csv.DictReader(line for line in text.splitlines() if not line.startswith("#")))
        assert len(rows) >= 50
        assert all(r["study_id"] == d["study_id"] and r["status"] == "digitised UNVERIFIED" for r in rows)
        assert {r["graph"] for r in rows} == {"main", "inset"}
        assert all(float(r["time_h"]) > 12.5 for r in rows if r["graph"] == "inset")
        # a value read at or below the 0 axis is flagged, never left as a plain concentration
        assert all(r["at_zero_line"] == "true" for r in rows if float(r["conc_ug_per_L"]) <= 0)


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_arms_without_a_figure_have_no_data(name):
    case = _case(name)
    with_data = {d["study_id"] for d in case["data"]}
    for s in case["studies"]:
        if s["id"] in NO_DATA:
            assert s["id"] not in with_data and "DATA NOT AVAILABLE" in s["sampling"]


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_fitted_values_only_in_answer(name):
    # data/: only the header comments (a digitised concentration may equal one of these numbers by chance)
    paths = [CASES / name / "case.yaml", CASES / name / "criteria.yaml", *sorted((CASES / name / "data").glob("*.csv"))]
    paths += sorted((CASES / name).glob("extraction/*.md")) + sorted((CASES / name).glob("extraction/*.py"))
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".csv":
            text = "\n".join(line for line in text.splitlines() if line.startswith("#"))
        tokens = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", text))
        assert not set(FITTED) & tokens, path.name
    # published model choices stay out of the strategist's case record too
    case_text = (CASES / name / "case.yaml").read_text(encoding="utf-8")
    body = "\n".join(line for line in case_text.splitlines() if not line.lstrip().startswith("#"))
    for word in ("Noyes", "fitted", "optimised", "adjusted", "the paper uses", "Rodgers", "lipophilicity value"):
        assert word not in body, word
    answer = (CASES / "C101-rivaroxaban-oral-base" / "answer" / "published_model.yaml").read_text(encoding="utf-8")
    assert all(v in answer for v in FITTED)
