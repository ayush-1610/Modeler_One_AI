"""FS-01: the benchmark case schema, validator and criteria freezing (validation/benchmark/). Runs on the schema fixture
under fixtures/benchmark_case/ (placeholders, not data); no engine, no AI model."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "validation" / "benchmark"
FIXTURE = Path(__file__).parent / "fixtures" / "benchmark_case" / "C000-placeholder-schema"
pytestmark = pytest.mark.req("FS-01")

sys.path.insert(0, str(BENCH))
_spec = importlib.util.spec_from_file_location("validate_case", BENCH / "validate_case.py")
vc = importlib.util.module_from_spec(_spec)
sys.modules["validate_case"] = vc
_spec.loader.exec_module(vc)


@pytest.fixture
def case(tmp_path):
    dest = tmp_path / FIXTURE.name
    shutil.copytree(FIXTURE, dest)
    return dest


def _problems(case_dir):
    return vc.validate(case_dir)[0]


def test_fixture_validates_and_is_not_frozen(case, capsys):
    assert vc.main([str(case)]) == 0
    assert "NOT FROZEN" in capsys.readouterr().out


def test_cli_exit_codes(case):
    cmd = [sys.executable, str(BENCH / "validate_case.py"), str(case)]
    assert subprocess.run(cmd, capture_output=True, check=False).returncode == 0
    shutil.rmtree(case / "answer")
    assert subprocess.run(cmd, capture_output=True, check=False).returncode == 1


def test_missing_answer_fails(case):
    shutil.rmtree(case / "answer")
    assert any("answer/ is missing" in p for p in _problems(case))


def test_unreferenced_csv_fails(case):
    (case / "data" / "extra.csv").write_text("a,b\n1,2\n")
    assert any("extra.csv is in data/ but not named" in p for p in _problems(case))


def test_named_csv_missing_fails(case):
    (case / "data" / "S1.csv").unlink()
    assert any("S1.csv is named in case.yaml but not in data/" in p for p in _problems(case))


def test_value_without_source_reference_fails(case):
    text = (case / "case.yaml").read_text().replace("ref: {page: 5, table: \"Table 3\"}", "ref: {}")
    (case / "case.yaml").write_text(text)
    assert any("model_inputs" in p and "page, figure, table or supplement" in p for p in _problems(case))


def test_confirmed_needs_who_and_date(case):
    text = (case / "case.yaml").read_text().replace("status: UNVERIFIED", "status: CONFIRMED")
    (case / "case.yaml").write_text(text)
    assert any("confirmed_by" in p for p in _problems(case))


def test_answer_reference_in_case_or_data_fails(case):
    (case / "data" / "S1.csv").write_text("time_h,conc\n# see answer/answer.txt\n")
    assert any("data/S1.csv" in p and "references answer/" in p for p in _problems(case))
    (case / "data" / "S1.csv").write_text("time_h,conc\n0,0\n")
    with (case / "case.yaml").open("a") as f:
        f.write("note: answer/answer.txt\n")
    assert any(p.startswith("blinding: case.yaml") for p in _problems(case))


def test_freeze_then_edit_fails_then_change_entry_passes(case):
    assert vc.main(["--freeze", str(case), "--by", "tester"]) == 0
    lock = (case / "criteria.lock").read_text()
    assert "sha256" in lock and "frozen_at" in lock and "tester" in lock
    assert _problems(case) == [] and vc.validate(case)[1] is True

    crit = case / "criteria.yaml"
    crit.write_text(crit.read_text().replace("gmfe_max: 1.5", "gmfe_max: 2.0"))
    assert any("changed after freezing" in p for p in _problems(case))

    new_hash = vc.sha256_of(crit)
    with (case / "case.yaml").open("a") as f:
        f.write(
            "criteria_changes:\n"
            f"  - {{new_sha256: {new_hash}, approved_by: owner, approved_on: 2026-12-10, reason: placeholder reason}}\n"
        )
    assert _problems(case) == []


def test_wrong_hash_in_change_entry_still_fails(case):
    vc.main(["--freeze", str(case)])
    crit = case / "criteria.yaml"
    crit.write_text(crit.read_text().replace("gmfe_max: 1.5", "gmfe_max: 2.0"))
    with (case / "case.yaml").open("a") as f:
        f.write(f"criteria_changes:\n  - {{new_sha256: {'0' * 64}, approved_by: o, approved_on: 2026-12-10, reason: r}}\n")
    assert any("changed after freezing" in p for p in _problems(case))


def test_freeze_refuses_an_invalid_case(case):
    shutil.rmtree(case / "answer")
    assert vc.main(["--freeze", str(case)]) == 1
    assert not (case / "criteria.lock").exists()


def test_refreeze_after_unapproved_edit_is_refused(case):
    vc.main(["--freeze", str(case)])
    old = (case / "criteria.lock").read_text()
    crit = case / "criteria.yaml"
    crit.write_text(crit.read_text().replace("gmfe_max: 1.5", "gmfe_max: 2.0"))
    assert vc.main(["--freeze", str(case)]) == 1
    assert (case / "criteria.lock").read_text() == old


def test_criteria_yaml_cannot_reference_answer(case):
    with (case / "criteria.yaml").open("a") as f:
        f.write("# answer/answer.txt\n")
    assert any(p.startswith("blinding: criteria.yaml") for p in _problems(case))


def test_prose_ending_in_answer_is_not_a_reference(case):
    text = (case / "case.yaml").read_text().replace("Placeholder question of interest.", "What is the answer")
    (case / "case.yaml").write_text(text)
    assert _problems(case) == []


def test_study_without_role_fails(case):
    text = (case / "case.yaml").read_text().replace("evaluation: [S2]", "evaluation: []")
    (case / "case.yaml").write_text(text)
    assert any("evidence role" in p for p in _problems(case))


def _edit(case, old, new):
    p = case / "case.yaml"
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new))


def test_unknown_scenario_tag_fails(case):
    _edit(case, "scenarios: [no-IV, food]", "scenarios: [no-IV, grapefruit]")
    assert any("scenarios" in p for p in _problems(case))


def test_origin_must_be_published_or_generated(case):
    _edit(case, "origin: published", "origin: invented")
    assert any("origin" in p for p in _problems(case))
    _edit(case, "origin: invented", "origin: generated")
    assert _problems(case) == []


def test_objective_needs_a_page_unless_not_stated(case):
    _edit(case, 'objective: {text: "Placeholder objective.", ref: {page: 1}}', 'objective: {text: "Placeholder objective."}')
    assert any("objective" in p and "needs a ref" in p for p in _problems(case))
    _edit(case, 'objective: {text: "Placeholder objective."}', "objective: {text: not stated}")
    assert _problems(case) == []


def test_why_pbpk_is_required(case):
    _edit(case, 'why_pbpk: {text: "not stated"}\n', "")
    assert any("why_pbpk" in p for p in _problems(case))
