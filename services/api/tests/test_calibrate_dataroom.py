"""The Data room's calibration tool (deploy/dev/calibrate_dataroom.py; plan 2026-11-24 §2.3, decision D2) end to end with
a scripted model that answers nothing: the key comes from the platform's key store, every paid call is priced and kept
on the platform's paid ledger, the run's cap pauses it (never fails it), and the report scores the room against the
hand-written answers. No model is called and no network is used."""

from __future__ import annotations

import base64
import json
import os
import re
import runpy
import sys
import time
from pathlib import Path
from typing import get_args

import pytest

from modeler_agents import llm
from modeler_agents.llm import ChatResult, ToolCall
from modeler_api import platform_settings

pytestmark = pytest.mark.req("T-47")
TOOL = Path(__file__).resolve().parents[3] / "deploy" / "dev" / "calibrate_dataroom.py"


class Scripted:
    provider = "anthropic"

    def __init__(self, model: str):
        self.model = model

    def complete(self, messages, tools):
        return ChatResult(content="nothing to add", tool_calls=(), finish_reason="end_turn",
                          usage={"input_tokens": 1000, "output_tokens": 100}, model=self.model)


@pytest.fixture
def server(tmp_path, monkeypatch):
    master = base64.b64encode(b"k" * 32).decode()
    monkeypatch.setenv("MODELER_READ_ROOT", str(tmp_path))
    monkeypatch.setenv("MODELER_MASTER_KEY", master)
    keys = platform_settings.KeyStore(str(tmp_path), master)
    keys.activate(keys.add("anthropic", "test", {"api_key": "sk-not-a-key"}, by="test")["id"])
    monkeypatch.setattr(llm, "chat_model_from_env", lambda env=None: Scripted(env["MODELER_LLM_MODEL"]))
    return tmp_path


def _run(monkeypatch, *args: str) -> None:
    monkeypatch.setattr(sys, "argv", ["calibrate_dataroom.py", *args])
    runpy.run_path(str(TOOL), run_name="__main__")


def test_a_dry_run_names_the_models_and_the_estimate_and_calls_nothing(server, monkeypatch, capsys):
    _run(monkeypatch, "--dry")
    out = capsys.readouterr().out
    assert "A8 anthropic/claude-opus-5-5" in out and "estimate $0.67" in out and "of $90" in out
    assert not (server / "_platform" / "calibration").exists()
    assert platform_settings.PaidSpend(str(server)).month_usd() == 0


def test_the_run_is_capped_priced_on_the_ledger_and_scored(server, monkeypatch, capsys):
    _run(monkeypatch, "--cap", "0.05", "--out", str(server / "out"))
    out = capsys.readouterr().out
    assert "PAUSED" in out and "COST $0.05" in out and "ACCURACY 0 of 60 right" in out
    (path,) = (server / "out").glob("*-claude-demo/report.json")      # each run in a folder of its own
    report = json.loads(path.read_text())
    assert report["score"]["of"] == 60 and report["usd"] == pytest.approx(0.05, abs=0.02)
    ledger = platform_settings.PaidSpend(str(server))
    assert ledger.month_usd() == pytest.approx(report["usd"]) and all(
        r["project_id"] == "calibration" for r in ledger.rows())
    # phase 0's baseline for the same run (plan 2026-11-28), printed and saved beside the report
    (baseline,) = json.loads(path.with_name("baseline.json").read_text())
    assert baseline["total"]["calls"] >= 1 and baseline["total"]["spent_usd"] == pytest.approx(report["usd"], abs=0.01)
    assert "Data room deliveries: 1 runs" in out and "question" in out


def test_the_in_house_preset_runs_on_the_servers_own_settings_when_keys_has_none(server, monkeypatch, capsys):
    monkeypatch.setenv("LITELLM_BASE", "http://127.0.0.1:4000/v1")
    monkeypatch.setenv("LITELLM_KEY", "sk-proxy")
    _run(monkeypatch, "--preset", "in-house", "--dry")
    assert "A8 litellm/qwen-coder" in capsys.readouterr().out
    monkeypatch.delenv("LITELLM_BASE")
    with pytest.raises(SystemExit, match="LITELLM_BASE and LITELLM_KEY in the secrets file"):
        _run(monkeypatch, "--preset", "in-house", "--dry")


def test_a_preset_whose_provider_has_no_active_key_stops_before_any_call(server, monkeypatch):
    with pytest.raises(SystemExit, match="no active nvidia key"):
        _run(monkeypatch, "--preset", "free", "--dry")


def test_a_model_that_cannot_answer_is_waited_for_as_the_app_does_and_the_same_run_goes_on(server, monkeypatch, capsys):
    import time

    from modeler_agents.run import LLMUnavailableError

    class OnceUnavailable(Scripted):
        failed = False

        def complete(self, messages, tools):
            if not OnceUnavailable.failed:
                OnceUnavailable.failed = True
                raise LLMUnavailableError("HTTP 429: Too Many Requests")
            return super().complete(messages, tools)

    waited: list[float] = []
    monkeypatch.setattr(llm, "chat_model_from_env", lambda env=None: OnceUnavailable(env["MODELER_LLM_MODEL"]))
    monkeypatch.setattr(time, "sleep", waited.append)
    _run(monkeypatch, "--cap", "0.05", "--out", str(server / "out"))
    out = capsys.readouterr().out
    assert "waiting 10 min" in out and len(waited) == 1 and 0 < waited[0] <= 600
    assert out.index("waiting 10 min") < out.index("  question  done")   # the same run went on after the wait


def test_the_report_says_what_the_room_holds_and_a_finished_runs_folder_can_be_shown_again(server, monkeypatch, capsys):
    """The in-house run of 2026-11-29 scored 8 of 60 with the study EX-01 'not found': the report now says which
    studies, dissolution and answers the room holds, so a study under another name is told from one never found."""
    _run(monkeypatch, "--cap", "0.05", "--out", str(server / "out"))
    out = capsys.readouterr().out
    assert "ROOM HOLDS studies: none" in out and "problems:" in out
    (folder,) = (server / "out").glob("*-claude-demo")
    _run(monkeypatch, "--show", str(folder))      # scored again by this code, with no model call
    shown = capsys.readouterr().out
    assert shown.startswith("ACCURACY 0 of 60 right") and "ROOM HOLDS studies: none" in shown

    tool = runpy.run_path(str(TOOL))                    # the hand-written answers' room holds the study and the lots
    from modeler_project.dataroom.synthetic import seed

    key = tool["holds"](tool["_room"](server / "key", lambda s: seed(s, confirmed=True)))
    assert key[0].startswith("ROOM HOLDS studies: 'EX-01' (") and "'LOT-R' pH 6.8" in key[1]


_FILE = re.compile(r"^File: (.+?)(?: \(|$)", re.MULTILINE)
_ITEM = re.compile(r"(?m)^- ([a-z0-9-]+) \(")
_VALUE = ("value", "unit", "quote", "part", "subject", "note")


def _reader(extractions, docs, submit: str, task: str, said: str) -> dict:
    """The checklist reader's answer (T79: A8's model reads each file into its frozen reading, naming no path) from the
    file's hand-written extraction: each item asked, its field's facts (a table item: its kind's tables), else not in
    the file; the open pass, the rest. The file is the one every first line of which the request shows."""
    from modeler_intake.room import document_parts
    from modeler_project.dataroom.doc_types import DocType, doc_types
    from modeler_project.dataroom.reading_checklists import checklists

    if submit == "submit_types":
        return {"types": ["other"]}
    path = next(p for p, d in docs.items()
                if all(ln.text in task for part in document_parts(d) for ln in part.lines[:3] if ln.text.strip()))
    doc, rec = docs[path], extractions.get(path, {})
    facts, tables = rec.get("facts", []), [{k: v for k, v in t.items() if k != "file"} for t in rec.get("tables", [])]
    items = checklists().for_types(doc_types(doc, name=doc.name).types)
    if submit == "submit_open":
        fields, kinds = {i.field for i in items if i.form != "table"}, {i.table_kind for i in items if i.table_kind}
        return {"facts": [{k: f.get(k, "") for k in ("field", *_VALUE)} for f in facts if f["field"] not in fields],
                "tables": [t for t in tables if t["kind"] not in kinds]}
    every = {i.id: i for t in get_args(DocType) for i in checklists().for_types((t,))}
    ids = [i for i in _ITEM.findall(task) if not said or f"- {i}:" in said]
    answers = []
    for i in ids:
        item = every[i]
        mine = ([t for t in tables if t["kind"] == item.table_kind] if item.form == "table"
                else [{k: f.get(k, "") for k in _VALUE} for f in facts if f["field"] == item.field])
        answers.append({"item": i, ("tables" if item.form == "table" else "values"): mine} if mine
                       else {"item": i, "not_in_file": True, "searched": [document_parts(doc)[0].name]})
    return {"answers": answers}


def _answering(parts_of, docs_of):
    """A scripted model whose answers code accepts for every stage: each submit tool is answered from the made-up
    delivery's hand-written answers (`synthetic`), so the answer cache is filled; the reader (T79) from the same
    extractions (`_reader`). Paid (anthropic) with usage, and one identity for every run, as the cache key holds
    `provider/model`."""
    from modeler_project.dataroom.synthetic import QUESTION, answers

    triage, extractions = answers(parts_of())
    docs = docs_of()
    by_file = {"submit_triage": {t.path: t.model_dump(mode="json") for t in triage},
               "submit_extraction": {e.file: e.model_dump(mode="json") for e in extractions}}

    class Answering:
        provider, calls = "anthropic", 0

        def __init__(self, model: str):
            self.model = model

        def complete(self, messages, tools):
            type(self).calls += 1
            submit = next(t["function"]["name"] for t in tools if t["function"]["name"].startswith("submit_"))
            task = messages[1]["content"]
            said = str(messages[-1].get("content", "")) if messages[-1]["role"] == "tool" else ""
            if said.startswith("saved"):            # code took the answer
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", model=self.model,
                                  usage={"input_tokens": 1000, "output_tokens": 100})
            if submit in ("submit_types", "submit_items", "submit_open"):
                answer = _reader(by_file["submit_extraction"], docs, submit, task, said)
            elif said:                              # anything else code refused: done, as before
                return ChatResult(content="DONE", tool_calls=(), finish_reason="stop", model=self.model,
                                  usage={"input_tokens": 1000, "output_tokens": 100})
            elif submit == "submit_question":
                answer = QUESTION.model_dump(mode="json")
            elif submit == "submit_writing":
                answer = {"findings": {}, "requests": {}}
            elif submit == "submit_review":
                answer = {"tables": [{"table": i, "ok": True, "issue": ""}
                                     for i in range(1, len(re.findall(r"^Table \d+ \(", task, re.MULTILINE)) + 1)]}
            else:
                answer = by_file[submit].get(_FILE.search(task).group(1), {"file": "", "tables": [], "facts": []})
            return ChatResult(content="", tool_calls=(ToolCall(id="c", name=submit, arguments=answer,
                                                               raw_arguments=json.dumps(answer)),),
                              finish_reason="tool_calls", model=self.model,
                              usage={"input_tokens": 1000, "output_tokens": 100})

    return Answering


@pytest.fixture
def answering(server, monkeypatch, tmp_path_factory):
    from modeler_intake.room import document_parts
    from modeler_project import FileProjectStore, Workspace
    from modeler_project.dataroom import DataRoomStore
    from modeler_project.dataroom.reading import read_uploads
    from modeler_project.dataroom.synthetic import delivery

    def docs_of() -> dict:
        store = DataRoomStore(Workspace(FileProjectStore(tmp_path_factory.mktemp("parts")), "t1", "p"))
        for name, data in delivery().items():
            store.add_upload(name, data, by="user:test")
        read_uploads(store, use_ocr=False, workers=1)
        return {f.path: doc for f in store.files() if not f.duplicate_of and (doc := store.doc(f.sha256)) is not None}

    def parts_of() -> dict[str, str]:
        return {path: found[0].name for path, doc in docs_of().items() if (found := document_parts(doc))}

    model = _answering(parts_of, docs_of)
    monkeypatch.setattr(llm, "chat_model_from_env", lambda env=None: model(env["MODELER_LLM_MODEL"]))
    return model


def _agains(folder: Path) -> list[Path]:
    return sorted(folder.glob("again-*"))


def test_a_finished_run_run_again_as_a_new_project_asks_no_model(answering, monkeypatch, capsys):
    # the first run is on claude-opus, not the default: --again takes the preset from the run's report.json, so a break
    # there (the default preset, whose cache keys all miss) shows as a different preset and as paid calls
    server_out = Path(os.environ["MODELER_READ_ROOT"]) / "out"
    _run(monkeypatch, "--preset", "claude-opus", "--cap", "50", "--out", str(server_out))
    (folder,) = server_out.glob("*-claude-opus")
    first_bytes = (folder / "report.json").read_bytes()
    first_baseline = (folder / "baseline.json").read_bytes()
    first_report = json.loads(first_bytes)
    paid_before = len(platform_settings.PaidSpend(os.environ["MODELER_READ_ROOT"]).rows())
    assert paid_before > 0
    capsys.readouterr()
    answering.calls = 0

    _run(monkeypatch, "--again", str(folder))                      # no --preset
    out = capsys.readouterr().out
    (again,) = _agains(folder)
    report = json.loads((again / "report.json").read_text())
    assert "REUSE the second run made 0 model calls" in out and answering.calls == 0
    assert report["calls"]["again"] == 0 and report["calls"]["first"] > 0 and report["usd"] == 0
    assert report["again_of"] == str(folder.resolve()) and report["preset"] == "claude-opus"
    assert report["cap_usd"] == 0 and first_report["cap_usd"] == 50          # --again defaults to $0: a cache miss stops
    ok = first_report["score"]["OK"]
    assert f"score {ok} of 60 (the first {ok} of 60)" in out
    assert out.startswith("preset claude-opus:")
    assert report["score"] == first_report["score"] and report["rows"] == first_report["rows"]     # rebuilt from the cache
    assert (folder / "report.json").read_bytes() == first_bytes and (folder / "baseline.json").read_bytes() == first_baseline
    ledger = platform_settings.PaidSpend(os.environ["MODELER_READ_ROOT"]).rows()
    assert len(ledger) == paid_before and not any(r["run_id"].startswith("again-") for r in ledger)
    assert json.loads((again / "baseline.json").read_text()) == []         # a run with no model call has no delivery row
    assert not any(r["project_id"] == again.name for r in ledger)

    time.sleep(1.1)                                        # the stamp is to the second
    _run(monkeypatch, "--again", str(folder))
    assert len(_agains(folder)) == 2 and answering.calls == 0
    assert json.loads(_agains(folder)[1].joinpath("report.json").read_text())["calls"]["again"] == 0


def test_again_needs_a_finished_run_and_runs_alone(server, monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(llm, "chat_model_from_env", lambda env=None: called.append(env) or Scripted(env["MODELER_LLM_MODEL"]))
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(SystemExit, match="no finished calibration run"):
        _run(monkeypatch, "--again", str(empty))
    for other in (["--dry"], ["--show", str(empty)]):
        with pytest.raises(SystemExit, match="one at a time"):
            _run(monkeypatch, "--again", str(empty), *other)
    (empty / "report.json").write_text(json.dumps({"preset": "claude-demo"}))      # a report but no run/ store
    with pytest.raises(SystemExit, match="no finished calibration run"):
        _run(monkeypatch, "--again", str(empty))
    with pytest.raises(SystemExit, match="needs a finished run's folder"):         # an empty value is not "no --again"
        _run(monkeypatch, "--again", "")
    (empty / "run").mkdir()
    for damaged in ("not json{", "[1, 2]", json.dumps({"cap_usd": 1})):       # not JSON, not an object, no preset
        (empty / "report.json").write_text(damaged)
        with pytest.raises(SystemExit, match="no finished calibration run"):
            _run(monkeypatch, "--again", str(empty))
    assert sorted(p.name for p in empty.iterdir()) == ["report.json", "run"] and list((empty / "run").iterdir()) == []
    (empty / "run").rmdir()
    assert called == [] and not _agains(empty) and not (empty / "run").exists()


def test_again_refuses_a_second_runs_own_folder(server, monkeypatch, capsys):
    _run(monkeypatch, "--cap", "0.05", "--out", str(server / "out"))
    (folder,) = (server / "out").glob("*-claude-demo")
    second = folder / "again-20990101T000000Z"
    second.mkdir()
    (second / "report.json").write_text(json.dumps({"preset": "claude-demo", "again_of": str(folder)}))
    called = []
    monkeypatch.setattr(llm, "chat_model_from_env", lambda env=None: called.append(env) or Scripted(env["MODELER_LLM_MODEL"]))
    with pytest.raises(SystemExit, match="no finished calibration run"):      # no run/ folder
        _run(monkeypatch, "--again", str(second))
    (second / "run").mkdir()                                          # even with one, a second run is refused
    with pytest.raises(SystemExit, match="first run's folder"):
        _run(monkeypatch, "--again", str(second))
    assert called == [] and [p.name for p in folder.glob("again-*")] == [second.name]
    assert sorted(p.name for p in second.iterdir()) == ["report.json", "run"]


def test_a_first_run_writes_its_report_before_it_reads_the_usage_rows_and_gets_the_5_50_cap(server, monkeypatch):
    from modeler_agents import usage_report

    seen = []
    real = usage_report.deliveries
    out_dir = server / "out"

    def spy(root):
        seen.append([p.exists() for p in out_dir.glob("*/report.json")])
        return real(root)

    monkeypatch.setattr(usage_report, "deliveries", spy)
    _run(monkeypatch, "--cap", "0.05", "--out", str(out_dir))
    assert seen == [[True]]                                  # read once, after report.json was written
    _run(monkeypatch, "--out", str(server / "out2"))
    (folder,) = (server / "out2").glob("*-claude-demo")
    assert json.loads((folder / "report.json").read_text())["cap_usd"] == 5.5


def test_again_in_the_same_second_stops_before_any_model_is_built(server, monkeypatch):
    import datetime as dt

    _run(monkeypatch, "--cap", "0.05", "--out", str(server / "out"))
    (folder,) = (server / "out").glob("*-claude-demo")
    frozen = dt.datetime(2099, 1, 2, 3, 4, 5, tzinfo=dt.UTC)

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    monkeypatch.setattr(dt, "datetime", Clock)
    (folder / "again-20990102T030405Z").mkdir()
    called = []
    monkeypatch.setattr(llm, "chat_model_from_env", lambda env=None: called.append(env) or Scripted(env["MODELER_LLM_MODEL"]))
    with pytest.raises(SystemExit, match="already started this second"):
        _run(monkeypatch, "--again", str(folder))
    assert called == [] and [p.name for p in folder.glob("again-*")] == ["again-20990102T030405Z"]
    assert list((folder / "again-20990102T030405Z").iterdir()) == []


def test_show_scores_a_second_runs_room_and_asks_no_model(answering, monkeypatch, capsys):
    server_out = Path(os.environ["MODELER_READ_ROOT"]) / "out"
    _run(monkeypatch, "--preset", "claude-opus", "--cap", "50", "--out", str(server_out))
    (folder,) = server_out.glob("*-claude-opus")
    first = json.loads((folder / "report.json").read_text())
    _run(monkeypatch, "--again", str(folder))
    (again,) = _agains(folder)
    capsys.readouterr()
    answering.calls = 0
    _run(monkeypatch, "--show", str(again))
    shown = capsys.readouterr().out
    assert shown.startswith(f"ACCURACY {first['score']['OK']} of 60 right") and "ROOM HOLDS" in shown
    assert answering.calls == 0
    _run(monkeypatch, "--show", str(folder))                          # a first run's folder is read as before
    assert capsys.readouterr().out == shown


def test_show_on_a_second_run_reads_the_first_runs_store_beside_it_not_the_recorded_path(answering, monkeypatch, capsys,
                                                                                          tmp_path):
    import shutil

    server_out = Path(os.environ["MODELER_READ_ROOT"]) / "out"
    _run(monkeypatch, "--cap", "50", "--out", str(server_out))
    (folder,) = server_out.glob("*-claude-demo")
    _run(monkeypatch, "--again", str(folder))
    (again,) = _agains(folder)
    capsys.readouterr()
    _run(monkeypatch, "--show", str(again))
    shown = capsys.readouterr().out
    moved = tmp_path / "copy"
    shutil.copytree(folder, moved)                                   # again_of still names the old place
    _run(monkeypatch, "--show", str(moved / again.name))
    assert capsys.readouterr().out == shown


def test_show_on_a_second_run_whose_first_runs_store_is_gone_names_it(server, monkeypatch):
    second = server / "out" / "again-20990101T000000Z"
    second.mkdir(parents=True)
    (second / "report.json").write_text(json.dumps({"preset": "claude-demo", "again_of": str(server / "out")}))
    with pytest.raises(SystemExit, match=re.escape(str(second.parent / "run"))):
        _run(monkeypatch, "--show", str(second))


def test_show_on_a_second_run_whose_project_is_not_in_the_first_runs_store_names_both(server, monkeypatch, capsys):
    # a renamed again-* folder: the store beside it is there, but holds no project of that name (it printed ACCURACY 0)
    _run(monkeypatch, "--cap", "0.05", "--out", str(server / "out"))
    (folder,) = (server / "out").glob("*-claude-demo")
    renamed = folder / "again-20990101T000000Z"
    renamed.mkdir()
    (renamed / "report.json").write_text(json.dumps({"preset": "claude-demo", "again_of": str(folder)}))
    capsys.readouterr()
    with pytest.raises(SystemExit, match=re.escape(f"{renamed.name} is not in the first run's store {folder / 'run'}")):
        _run(monkeypatch, "--show", str(renamed))
    assert "ACCURACY" not in capsys.readouterr().out


def test_again_asks_again_for_a_file_the_triage_guard_now_says_holds_inputs(answering, monkeypatch, capsys):
    # the live run of 2026-12-04: A7 sorted the synopsis as context and the guard of that day let it through, so it was
    # never extracted; --again under today's guard must not reuse that sort: the synopsis is asked again and extracted
    import dataclasses

    from modeler_agents.dataroom import stages

    answer = answering.complete

    def context_for_the_synopsis(self, messages, tools):
        out = answer(self, messages, tools)
        calls = tuple(dataclasses.replace(c, arguments={**c.arguments, "purpose": "context"})
                      if c.name == "submit_triage" and str(c.arguments.get("path", "")).endswith("synopsis.pdf") else c
                      for c in out.tool_calls)
        return dataclasses.replace(out, tool_calls=calls)

    server_out = Path(os.environ["MODELER_READ_ROOT"]) / "out"
    with monkeypatch.context() as day:
        day.setattr(answering, "complete", context_for_the_synopsis)
        day.setattr(stages, "_holds_inputs", lambda doc: "")
        _run(monkeypatch, "--preset", "claude-opus", "--cap", "50", "--out", str(server_out))
    (folder,) = server_out.glob("*-claude-opus")
    first = json.loads((folder / "report.json").read_text())
    assert any(r["what"].startswith("EX-01 study.design") and r["status"] == "MISSING" for r in first["rows"])
    capsys.readouterr()
    answering.calls = 0

    _run(monkeypatch, "--again", str(folder), "--cap", "50")
    out = capsys.readouterr().out
    (again,) = _agains(folder)
    report = json.loads((again / "report.json").read_text())
    assert answering.calls > 0 and report["calls"]["again"] > 0, out[-600:]
    assert any(r["what"].startswith("EX-01 study.design") and r["status"] == "OK" for r in report["rows"])
    assert report["score"]["OK"] > first["score"]["OK"]
