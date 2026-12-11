"""FS-02b: C113 / C114 metformin (Hanke 2020, PMID 32449077) extracted into benchmark case folders. Both must validate
unfrozen; the sources are the batch-04 files unedited; every digitised CSV carries its figure, calibration and status;
evidence roles follow the paper's own training / test labels; the paper's fitted values appear only in answer/; the
digitisation reproduces from the ESM and agrees with the one snapshot arm read for the cross-check."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "validation" / "benchmark"
FS = ROOT / "docs" / "research" / "fitting-patterns"
CASES = FS / "cases"
EXTRACTION = CASES / "C113-metformin-oct2-pgx" / "extraction"
INCOMING = FS / "incoming" / "batch-04" / "fulltext" / "32449077"
pytestmark = pytest.mark.req("FS-02")


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


vc = _module("validate_case", BENCH / "validate_case.py")
arms_mod = _module("metformin_arms", EXTRACTION / "arms.py")

SPLITS = {"C113-metformin-oct2-pgx": "development", "C114-metformin-renal": "evaluation"}
SHORT = {"C113-metformin-oct2-pgx": "C113", "C114-metformin-renal": "C114"}
SOURCES = {"PMC7658088.xml": "2391fc25a4ac7a3b616dad53d1e491ab167374973ef94cf4937111f3c1e3a1b8",
           "40262_2020_896_MOESM1_ESM.pdf": "86a898ea391f93b0049cc02fc746ce96b6799208d31b2323dd48a8f8fd1c60bf"}
# values the ESM marks "Optimized" (Table S2.3.1, ESM p. 10) or fits to the Sirtori CKD data (Table S8.3.1 footnote b),
# as printed; the optimised fed Weibull time equals the fasted literature input and cannot be blinded (README)
FITTED = ("367.57", "76.47", "641.19", "5.17E+04", "1.38E+05", "165.69", "8.49E-07", "1.16E-05", "0.11", "1.027", "0.758")
# model choices of the paper (Assumed / Calculated / hypothesis), also kept out of the strategist's files
CHOICES = ("2.30E-04", "1.87E-07", "1.11E-06", "116.6", "1.33", "2.99", "0.019", "0.026", "0.045", "0.144")
TOKEN = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?![\w.])")


def _case(name):
    return yaml.safe_load((CASES / name / "case.yaml").read_text(encoding="utf-8"))


def _rows(path):
    text = path.read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.startswith("#")], list(
        csv.DictReader(line for line in text.splitlines() if not line.startswith("#")))


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_case_validates_unfrozen_and_unverified(name):
    problems, frozen = vc.validate(CASES / name)
    assert problems == []
    assert not frozen  # criteria are proposals until the owner approves them
    case = _case(name)
    assert case["split"] == SPLITS[name] and case["tier"] == 2 and case["origin"] == "published"
    assert case["extraction"]["status"] == "UNVERIFIED"
    answer = yaml.safe_load((CASES / name / "answer" / "published_model.yaml").read_text(encoding="utf-8"))
    assert answer["status"] == "UNVERIFIED" and answer["case_id"] == name


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_sources_are_the_batch04_files_unedited(name):
    for fname, sha in SOURCES.items():
        data = (CASES / name / "sources" / fname).read_bytes()
        assert hashlib.sha256(data).hexdigest() == sha
        assert data == (INCOMING / fname).read_bytes()


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_every_csv_carries_figure_calibration_and_status(name):
    case = _case(name)
    for d in case["data"]:
        assert d["origin"] == "digitized" and d["ref"]["figure"].startswith("ESM Fig S") and d["ref"]["page"]
        comments, rows = _rows(CASES / name / "data" / d["file"])
        assert any("digitised, UNVERIFIED" in line for line in comments)
        assert any(line.startswith("# calibration: x linear point") and " y log point " in line for line in comments)
        assert rows and all(r["study_id"] == d["study_id"] and r["status"] == "digitised UNVERIFIED" for r in rows)
        assert all(float(r["conc"]) > 0 and r["conc_unit"] in {"µg/ml", "ng/ml", "pg/ml"} for r in rows)
        assert all(r["time_unit_as_plotted"] in {"h", "min"} for r in rows)
    for s in case["studies"]:
        assert s["ref"]["table"] and s["ref"]["figure"] and s["ref"]["page"]
    for m in case["model_inputs"]:
        assert m["ref"].get("page") or m["ref"].get("supplement")


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_evidence_roles_follow_the_papers_training_and_test_labels(name):
    case = _case(name)
    arms = [a for a in arms_mod.ARMS if a["case"] == SHORT[name]]
    assert {s["id"] for s in case["studies"]} == {a["id"] for a in arms}
    for a in arms:
        label = a["row"].split("|")[-2].strip()
        role = "development" if label == "training" else "evaluation"
        assert label in {"training", "test"} and a["id"] in case["evidence_roles"][role]


def test_c114_holds_out_every_oral_ckd_study():
    roles = _case("C114-metformin-renal")["evidence_roles"]
    assert all(sid.startswith("sirtori1978-iv") for sid in roles["development"])
    oral_ckd = [s for s in roles["evaluation"] if "ckd" in s]
    assert len(oral_ckd) == 12 and not set(oral_ckd) & set(roles["development"])


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_fitted_values_only_in_answer(name):
    paths = [CASES / name / "case.yaml", CASES / name / "criteria.yaml", *sorted((CASES / name / "data").glob("*.csv"))]
    paths += sorted(EXTRACTION.glob("*.md")) + sorted(EXTRACTION.glob("*.py")) + sorted(EXTRACTION.glob("*.yaml"))
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".csv":  # data rows may equal a fitted number by chance; check the header only
            text = "\n".join(line for line in text.splitlines() if line.startswith("#"))
        tokens = {t.upper() for t in TOKEN.findall(text)}
        assert not set(FITTED) & tokens, path.name
        assert not set(CHOICES) & tokens, path.name
    # the PMAT Hill coefficient the model uses is a model choice; the case gives only the literature value
    hill = [m for m in _case(name)["model_inputs"] if "Hill" in m["name"]]
    assert [m["value"] for m in hill] == ["2.64"]
    case_text = (CASES / name / "case.yaml").read_text(encoding="utf-8")
    body = "\n".join(line for line in case_text.splitlines() if not line.lstrip().startswith("#"))
    for word in ("Optimized", "optimised", "fitted", "Hypothesis", "intact nephron", "induction", "kcat"):
        assert word not in body, word
    answer = (CASES / name / "answer" / "published_model.yaml").read_text(encoding="utf-8")
    if name.startswith("C113"):
        assert all(v in answer for v in FITTED[:9])
    else:
        assert "1.027" in answer and "0.758" in answer


def test_digitisation_reproduces_from_the_esm():
    dig = _module("metformin_digitise", EXTRACTION / "digitise.py")
    panels = {(p["page"], p["panel"]): p for p in dig.panel_records(CASES / "C113-metformin-oct2-pgx" / "sources" /
                                                                     "40262_2020_896_MOESM1_ESM.pdf")}
    assert max(max(p["x_resid"], p["y_resid"]) for p in panels.values()) < 0.05  # PDF points
    for a in arms_mod.ARMS:
        case = next(n for n, s in SHORT.items() if s == a["case"])
        _, rows = _rows(CASES / case / "data" / f"{a['id']}.csv")
        p = panels[(a["page"], a["panel"])]
        series = p["series"][next(k for k in p["series"] if k.startswith(a["legend"]))]
        assert [float(r["conc"]) for r in rows] == pytest.approx([q["conc"] for q in series], rel=1e-3)


def test_snapshot_cross_check_one_arm():
    # the OSP snapshot is read only to cross-check one digitised arm (brief difference 4); nothing is copied from it
    snap = json.loads((ROOT / "services" / "engine-worker" / "golden" / "fixtures" / "Metformin-Model.json").read_text())
    obs = next(o for o in snap["ObservedData"] if o["Name"] == "Stopfer_2016, po 390 mg, Plasma, n=20")
    _, rows = _rows(CASES / "C113-metformin-oct2-pgx" / "data" / "stopfer2016-po-tab-500mg.csv")
    assert [float(r["time_h"]) for r in rows] == pytest.approx(obs["BaseGrid"]["Values"], abs=0.01)
    assert [float(r["conc"]) for r in rows] == pytest.approx(obs["Columns"][0]["Values"], rel=0.002)


@pytest.mark.parametrize("name", sorted(SPLITS))
def test_criteria_use_the_owners_acceptance_rule(name):
    # owner, 2026-12-11 (FS-28): |PE| < 10 % for AUC and Cmax of every simulation, development and evaluation alike
    crit = yaml.safe_load((CASES / name / "criteria.yaml").read_text(encoding="utf-8"))
    assert {e["study_id"] for e in crit["exposure"]} == {s["id"] for s in _case(name)["studies"]}
    for e in crit["exposure"]:
        assert e["pe_limit_pct"] == 10 and e["auc_ratio"] == [0.9, 1.1] and e["cmax_ratio"] == [0.9, 1.1]
