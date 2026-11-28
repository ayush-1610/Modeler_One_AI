"""The validation set (validation/): each committed project is whole and consistent (its zip is its client folder, its
value key loads, its expected results have the schema the checker reads), the generator's statistics agree with the
platform's own (two independent implementations of the 2x2 crossover), and the checker runs on a project not yet
started. No AI model, no engine, no LibreOffice: the projects are read as committed."""

from __future__ import annotations

import importlib.util
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = sorted(p for p in (ROOT / "validation" / "projects").glob("[0-9][0-9]-*") if p.is_dir())
pytestmark = pytest.mark.req("T-47")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_there_are_projects():
    assert PROJECTS, "no validation project under validation/projects"


@pytest.mark.parametrize("project", PROJECTS, ids=[p.name for p in PROJECTS])
def test_a_project_is_whole_and_its_zip_is_its_client_folder(project):
    from modeler_project.value_key import load_key

    for part in ("README.md", "expected/EXPECTED_RESULTS.md", "expected/expected.json", "expected/value_key.xlsx"):
        assert (project / part).is_file(), part
    (archive,) = (project / "upload").glob("*.zip")
    folder = project / "client-delivery"
    on_disk = {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    with zipfile.ZipFile(io.BytesIO(archive.read_bytes())) as z:
        zipped = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    assert zipped == on_disk                                       # the zip uploaded is the folder a person reads
    assert len(load_key((project / "expected/value_key.xlsx").read_bytes(), "value_key.xlsx").rows) > 0
    e = json.loads((project / "expected/expected.json").read_text())
    assert e["schema"] == "validation-expected/1" and e["project"] == project.name
    assert {"dataroom", "start", "inputs", "plan", "campaign"} <= set(e)
    files = e["dataroom"].get("files", {})
    names = {n.split("/", 1)[1] for n in zipped}
    for name in [*files.get("unsupported", []), *files.get("needs_ocr", [])]:
        assert name in names, name
    if "count" in files:
        assert files["count"] == len(zipped)


def test_the_generators_crossover_agrees_with_the_platforms():
    from pbpk_domain.bioequivalence import crossover_be as platform

    nca = _load("validation_nca", ROOT / "validation" / "generator" / "lib" / "nca.py")
    rng = np.random.default_rng(7)
    seqs = ["TR"] * 11 + ["RT"] * 13                                # unbalanced on purpose
    test = list(np.exp(rng.normal(math.log(1000), 0.25, 24)))
    ref = [t * math.exp(rng.normal(-0.03, 0.15)) for t in test]
    ours = nca.crossover_be(list(zip(seqs, test, ref, strict=True)))
    theirs = platform(test, ref, seqs)
    assert ours.gmr == pytest.approx(100 * theirs.geometric_mean_ratio, rel=1e-9)
    assert ours.ci_low == pytest.approx(100 * theirs.ci_lower, rel=1e-9)
    assert ours.ci_high == pytest.approx(100 * theirs.ci_upper, rel=1e-9)
    assert ours.cv_w == pytest.approx(100 * math.sqrt(math.exp(theirs.mse) - 1), rel=1e-9)


def test_there_are_the_five_projects():
    assert [p.name[:2] for p in PROJECTS] == ["01", "02", "03", "04", "05"]


@pytest.mark.parametrize("project", PROJECTS, ids=[p.name for p in PROJECTS])
def test_the_checker_says_not_reached_for_a_project_not_yet_started(project, tmp_path):
    from modeler_project import FileProjectStore, Workspace

    checker = _load("validation_check", ROOT / "validation" / "check_project.py")
    (tmp_path / "t1" / "projects" / "p1").mkdir(parents=True)
    Workspace(FileProjectStore(tmp_path), "t1", "p1")
    expected = json.loads((project / "expected/expected.json").read_text())
    lines = checker.Checker(expected, tmp_path, None, "p1").run()
    assert lines and {line.verdict for line in lines} == {checker.NOT_REACHED}
