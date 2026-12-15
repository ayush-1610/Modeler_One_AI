"""T89 (spec 2026-12-10 §5.8, goal G6): a Data room change counts only when validation projects 1-5 pass as a zip and as
loose files. Each project's room is built from readings a real model made once and `validation/record_readings.py`
recorded, with a model that refuses every call: no AI model, no engine.

The first four tests are the proof (plan §T89). A project with no recording is skipped, and says so: a skip proves
nothing. The tests after them check the harness itself, on every run: both routes give the same files under the same
reading keys, and a recording replays by both routes. The reader they use is scripted, so nothing they read is a
result."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from modeler_agents.dataroom.checklist_reader import reading_version
from modeler_agents.llm import ChatResult, ToolCall
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.reading_checklists import checklists
from modeler_project.dataroom.scoring import quoted_facts

pytestmark = pytest.mark.req("T89")

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)                       # type: ignore[arg-type]
    sys.modules[name] = module
    spec.loader.exec_module(module)                                      # type: ignore[union-attr]
    return module


rr = _load("validation_record_readings", ROOT / "validation" / "record_readings.py")

# The rows of each project's value key its tables must give (found, rounding included): not lower than before the switch
# to frozen readings (T79). Where each number comes from:
TABLES_FLOOR = {
    "01-metformin-vbe": 1029,        # the best run of the room before T79 (validation/RUNS.md 2026-11-28): 1029 of 1032
    "02-dapagliflozin-food": 773,    # no run before T79 scored it: every row of its key
    "03-midazolam-ddi": 1770,        # every row: code describes its datasets, before T79 as after (measured 2026-12-11)
    "04-voriconazole-pgx": 828,      # expected.json `value_score`: the tables described as the files lay them out
    "05-digoxin-renal": 1156,        # no run before T79 scored it: every row but urine and CL/F, which the room reads not
}


def _needs_recording(project: str) -> None:
    if not rr.recorded(project):
        pytest.skip(f"{project}: no recorded readings yet, so nothing is proved for it. validation/record_readings.py "
                    "records them with a real model (paid: the owner's yes first)")


@pytest.fixture(scope="module")
def replayed(tmp_path_factory):
    """Each project's room by each route, built once from its recorded readings."""
    built: dict[tuple[str, str], tuple] = {}

    def get(project: str, route: str):
        if (project, route) not in built:
            _needs_recording(project)
            built[project, route] = rr.replay(project, route, tmp_path_factory.mktemp(f"{project}-{route}"))
        return built[project, route]

    return get


# --- the proof (plan §T89) --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("project", rr.PROJECTS)
@pytest.mark.parametrize("route", rr.ROUTES)
def test_room_from_frozen_readings(project: str, route: str, replayed):
    store, run, model = replayed(project, route)
    assert run["state"] == "done", run["error"]
    assert model.calls == 0
    other, other_run, _model = replayed(project, next(r for r in rr.ROUTES if r != route))
    assert other_run["state"] == "done", other_run["error"]
    assert rr.facts_hash(store) == rr.facts_hash(other)              # the same facts by both routes


@pytest.mark.parametrize("project", rr.PROJECTS)
def test_quoted_facts_score(project: str, replayed):
    store, run, _model = replayed(project, "zip")
    assert run["state"] == "done", run["error"]
    got = rr.fact_score(project, store)
    print(f"{project}: {got.found} facts found; flagged for a person: {list(got.flagged) or 'none'}")
    assert got.wrong == () and got.missing == (), (f"wrong: {list(got.wrong)}\nmissing: {list(got.missing)}\n"
                                                   f"flagged: {list(got.flagged)}")


@pytest.mark.parametrize("project", rr.PROJECTS)
def test_tables_score_unchanged(project: str, replayed):
    store, run, _model = replayed(project, "zip")
    assert run["state"] == "done", run["error"]
    totals = rr.table_score(project, store)
    assert totals["found"] + totals["found_rounded"] >= TABLES_FLOOR[project], totals


def test_bp_ratio_not_in_file_project_1(replayed):
    """The delivery gives no blood-to-plasma ratio (the room asks the client for it): every file asked for one says so,
    and no number stands for it."""
    store, run, _model = replayed("01-metformin-vbe", "zip")
    assert run["state"] == "done", run["error"]
    facts, items = quoted_facts(store.ws)
    asked = [i for i in items if i.field == "adme.bp_ratio"]
    assert asked, "no file was asked for the blood-to-plasma ratio"
    assert all(i.state in ("not_in_file", "read") for i in asked), asked
    assert any(i.state == "not_in_file" for i in asked), asked
    # a file may state that it was not measured: a statement is read, a number is not
    numbers = [f.fact for f in facts if f.ok and f.fact.field == "adme.bp_ratio" and f.number is not None]
    assert not numbers, numbers


# --- the harness, checked on every run --------------------------------------------------------------------------------


@pytest.mark.parametrize("project", rr.PROJECTS)
def test_both_routes_give_the_same_files_under_the_same_reading_keys(project: str, tmp_path):
    """A recording is found by a file's content and the reader's version: the zip and the loose files must give the
    reader the same contents, parsed the same."""
    keys = {}
    for route in rr.ROUTES:
        store = rr.room(project, route, tmp_path / route, route)
        read_uploads(store, use_ocr=True, workers=1)
        keys[route] = {(f.sha256, reading_version(doc, checklists=checklists(), ocr=bool(f.ocr_pages)))
                       for f in store.files() if f.state in ("read", "partly_read") and (doc := store.doc(f.sha256))}
    expected = rr.expected(project)["files"]
    assert keys["zip"] == keys["loose"]
    assert len({sha for sha, _version in keys["zip"]}) == expected["read"]


class ScriptedReader:
    """Not a model: it types a file it is asked to as "other", finds no checklist item, and quotes each file's first
    line as its title. Enough to freeze readings that hold facts, so a replay can be compared."""

    provider, model = "scripted", "reader-for-the-harness"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatResult:
        self.calls += 1
        last = messages[-1]
        if last["role"] == "tool" and str(last["content"]).startswith("saved"):
            return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", usage={}, model=self.model)
        submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
        task = messages[1]["content"]
        if submit == "submit_types":
            answer: dict[str, Any] = {"types": ["other"]}
        elif submit == "submit_open":
            first = re.search(r"^(\S+) L\d+: (.*\S)", task, re.MULTILINE)
            answer = {"tables": [], "facts": [] if first is None else
                      [{"field": "study.title", "value": first[2], "quote": first[2], "part": first[1]}]}
        else:
            parts = list(dict.fromkeys(re.findall(r"^(\S+) L\d+:", task, re.MULTILINE)
                                       or re.findall(r"^(\S+): \d+ lines", task, re.MULTILINE)))
            answer = {"answers": [{"item": i, "not_in_file": True, "searched": parts}
                                  for i in re.findall(r"^- ([a-z0-9-]+) \(", task, re.MULTILINE)]}
        return ChatResult(content="", finish_reason="tool_calls", usage={}, model=self.model, tool_calls=(
            ToolCall(id=f"c{self.calls}", name=submit, arguments=answer, raw_arguments=json.dumps(answer)),))


# project 3: datasets code reads beside documents a model reads; project 5: a figure read from a copy, by OCR
@pytest.mark.parametrize("project", ["03-midazolam-ddi", "05-digoxin-renal"])
def test_a_recording_replays_by_both_routes_with_no_model(project: str, tmp_path):
    fixtures, reader = tmp_path / "fixtures", ScriptedReader()
    manifest = rr.record(project, reader, fixtures, tmp_path / "work")
    assert reader.calls > 0 and manifest["files"] and rr.recorded(project, fixtures)
    again = ScriptedReader()
    rr.record(project, again, fixtures, tmp_path / "work")           # what is read already is not read again
    assert again.calls == 0
    rooms = {route: rr.replay(project, route, tmp_path / route, fixtures) for route in rr.ROUTES}
    for store, run, model in rooms.values():
        assert run["state"] == "done", run["error"]
        assert model.calls == 0
        assert quoted_facts(store.ws)[0], "the replayed room holds the recorded facts"
    assert rr.facts_hash(rooms["zip"][0]) == rr.facts_hash(rooms["loose"][0])


def test_a_replay_with_a_file_not_recorded_asks_the_model_and_fails(tmp_path):
    fixtures = tmp_path / "fixtures"
    manifest = rr.record("03-midazolam-ddi", ScriptedReader(), fixtures, tmp_path / "work")
    (fixtures / "03-midazolam-ddi" / f"{next(iter(manifest['files']))}.json").unlink()
    _store, run, model = rr.replay("03-midazolam-ddi", "zip", tmp_path / "replay", fixtures)
    assert model.calls == 1 and run["state"] == "failed"
    assert "Record again" in run["error"]


def test_a_recording_with_a_file_that_broke_writes_nothing(tmp_path):
    """T95: the run goes on past a file whose reading raised, and ends done; a recording stands for the whole delivery."""
    class Breaks(ScriptedReader):
        def complete(self, messages, tools):
            if not getattr(self, "broke", False):
                self.broke = True
                raise RuntimeError("the reader broke")
            return super().complete(messages, tools)

    with pytest.raises(RuntimeError, match="1 files were not read.*the reader broke"):
        rr.record("03-midazolam-ddi", Breaks(), tmp_path / "fixtures", tmp_path / "work")
    assert not (tmp_path / "fixtures").exists()


def test_the_recording_script_calls_nothing_without_a_yes(monkeypatch, capsys):
    monkeypatch.setattr(rr, "_paid_model", lambda *a: pytest.fail("a paid model was set up without --yes"))
    assert rr.main(["--project", "03-midazolam-ddi"]) == 0
    assert "nothing was called" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        rr.main(["--project", "03-midazolam-ddi", "--yes"])          # a yes needs its cap


def test_a_committed_recording_was_read_by_a_real_model():
    """A scripted or stand-in reading is never evidence: nothing committed under fixtures/readings may be one."""
    for path in rr.FIXTURES.glob(f"*/{rr.MANIFEST}"):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        assert manifest["provider"] == "anthropic", path
        for sha, file in manifest["files"].items():
            assert all(m.startswith("anthropic/") for m in file["models"]), (path, sha)
