"""Record the readings CI replays (plan 2026-12-11 §T89, spec 2026-12-10 §5.8): each validation project's files read
once by a real model into frozen readings, kept in `packages/project-model/tests/fixtures/readings/<project>/`.
`tests/validation/test_frozen_readings.py` then builds each project's room from them, from its zip and from its loose
files, with no model.

LIVE: it calls a paid model. Without --yes it prints the estimate and calls nothing; --yes needs --cap, the most it may
spend in dollars.

    uv run python validation/record_readings.py                                     # the estimate; no model is called
    uv run python validation/record_readings.py --yes --cap 30                      # record all five
    uv run python validation/record_readings.py --project 03-midazolam-ddi --yes --cap 8

The key: ANTHROPIC_API_KEY in the environment (it is never written anywhere), or, when MODELER_READ_ROOT and
MODELER_MASTER_KEY are set (the server), the active Anthropic key of Admin → Keys, whose month cap and ledger then count
this spend too. The model: --model (default claude-sonnet-5-5, the server's).

What was read is kept in --work (default ~/.cache/modeler-readings, outside the repository), so a run stopped by the cap
goes on where it stopped: a file already read by this reader costs nothing.

Record again whenever the reader version changes (the checklists, the reading prompt, the line reader, the parser): the
replay then finds no reading and asks the model, which the test refuses.

What is written per project:
- `<sha256>.json`: each file's frozen reading, as the tenant's store keeps it (no path in it);
- `<sha256>.doc.json`: for a scanned file, the text OCR gave when it was read, so a replay on another machine reads the
  same lines;
- `recorded.json`: when, which model, how many calls, what it cost.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from modeler_agents.dataroom import run_room
from modeler_agents.dataroom.cost import estimate, files_to_do, reader_conversations
from modeler_agents.llm import ChatModel, chat_model_from_env
from modeler_agents.spend import SpendBudget, guard_paid
from modeler_intake.room import is_junk
from modeler_intake.source_model import SourceDocument
from modeler_project import FileProjectStore, Workspace
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.file_readings import FileReading, ReadingStore
from modeler_project.dataroom.scoring import from_dataroom, quoted_facts
from modeler_project.value_key import load_key
from modeler_project.value_score import score, score_facts

ROOT = Path(__file__).resolve().parents[1]
PROJECTS_DIR = ROOT / "validation" / "projects"
FIXTURES = ROOT / "packages" / "project-model" / "tests" / "fixtures" / "readings"
PROJECTS = ("01-metformin-vbe", "02-dapagliflozin-food", "03-midazolam-ddi", "04-voriconazole-pgx", "05-digoxin-renal")
ROUTES = ("zip", "loose")
MODEL = "claude-sonnet-5-5"
MANIFEST = "recorded.json"
SCHEMA = "recorded-readings/1"
TENANT, BY = "validation", "user:validation"


class NoModel:
    """The model a replay is given: every call is refused, and counted."""

    provider, model = "none", "no-model"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        self.calls += 1
        raise AssertionError("a model was asked: a file has no recorded reading by this reader (the checklists, the "
                             "reading prompt or a parser changed?). Record again: validation/record_readings.py")


# --- the two upload routes --------------------------------------------------------------------------------------------


def delivery(project: str, route: str) -> list[tuple[str, bytes]]:
    """The project's delivery as the route uploads it: its zip, or each of its files by its own name (as files picked
    one by one in a browser arrive; a name two folders share keeps its path)."""
    folder = PROJECTS_DIR / project
    if route == "zip":
        (archive,) = (folder / "upload").glob("*.zip")
        return [(archive.name, archive.read_bytes())]
    if route != "loose":
        raise ValueError(f"no upload route {route!r}: one of {', '.join(ROUTES)}")
    root = folder / "client-delivery"
    paths = [p.relative_to(root) for p in sorted(root.rglob("*")) if p.is_file() and not is_junk(str(p.relative_to(root)))]
    names = [p.name for p in paths]
    return [(p.name if names.count(p.name) == 1 else str(PurePosixPath(p)), (root / p).read_bytes()) for p in paths]


def room(project: str, route: str, root: Path, project_id: str) -> DataRoomStore:
    """A new project's Data room under `root`, holding the delivery uploaded by `route`."""
    store = DataRoomStore(Workspace(FileProjectStore(root), TENANT, project_id))
    for name, data in delivery(project, route):
        store.add_upload(name, data, by=BY)
    return store


def _stages(store: DataRoomStore, stages: list[str], chat_for: Callable[[str], ChatModel | None]) -> dict[str, Any]:
    return run_room(store, chat_for=chat_for, actor=BY, stages=stages, workers=1)


def unread(store: DataRoomStore) -> list[str]:
    """What the extract pass could not read, file by file (no answer, or an error). A run goes on past such a file and ends
    "done" (T95), so a recording or a replay, which stand for the whole delivery, check this and not the state alone."""
    return store.stage_notes("extract")


# --- replaying --------------------------------------------------------------------------------------------------------


def recorded(project: str, fixtures: Path = FIXTURES) -> bool:
    return (fixtures / project / MANIFEST).is_file()


def _readings(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.json") if p.name != MANIFEST and not p.name.endswith(".doc.json"))


def replay(project: str, route: str, root: Path, fixtures: Path = FIXTURES) -> tuple[DataRoomStore, dict[str, Any], NoModel]:
    """The project's room built by one upload route from its recorded readings, with a model that refuses every call:
    the room, its run's record and that model. `root` is a folder of its own: its tenant's reading store is filled with
    the recorded readings, as the run that recorded them froze them."""
    store = room(project, route, root, f"{project}-{route}")
    readings = ReadingStore(store.ws)
    for path in _readings(fixtures / project):
        reading = FileReading.model_validate_json(path.read_text(encoding="utf-8"))
        readings.put(reading.model_copy(update={"reading_id": ""}))
    model = NoModel()
    run = _stages(store, ["read"], lambda agent: None)
    if run["state"] != "done":
        return store, run, model
    # a scan's text as it was read when recorded: another machine's OCR may differ by a character
    for path in sorted((fixtures / project).glob("*.doc.json")):
        sha = path.name.removesuffix(".doc.json")
        if store.doc(sha) is not None:
            store.put_doc(sha, SourceDocument.model_validate_json(path.read_text(encoding="utf-8")))
    run = _stages(store, ["extract"], lambda agent: model if agent == "A8" else None)
    if run["state"] == "done" and (left := unread(store)):
        run = run | {"state": "failed", "error": f"{len(left)} files were not read: {'; '.join(left)}"}
    return store, run, model


def facts_hash(store: DataRoomStore) -> str:
    """One hash of everything the room read, by content: each file's extraction (its facts and tables) without the path,
    which is each upload route's own."""
    rows = []
    for f in store.files():
        got = store.extraction(f.sha256)
        if got is None or f.duplicate_of:
            continue
        body = got[0].model_dump(mode="json")
        body.pop("file", None)
        for entry in [*body.get("facts", []), *body.get("tables", [])]:
            entry.pop("file", None)
        rows.append([f.sha256, body])
    return hashlib.sha256(json.dumps(sorted(rows, key=lambda r: r[0]), sort_keys=True).encode()).hexdigest()


# --- the scores -------------------------------------------------------------------------------------------------------


def expected(project: str) -> dict[str, Any]:
    return json.loads((PROJECTS_DIR / project / "expected" / "expected.json").read_text(encoding="utf-8"))["dataroom"]


def fact_score(project: str, store: DataRoomStore):
    facts, items = quoted_facts(store.ws)
    return score_facts(expected(project), facts, items=items)


def table_score(project: str, store: DataRoomStore) -> dict[str, int]:
    key = load_key((PROJECTS_DIR / project / "expected" / "value_key.xlsx").read_bytes(), "value_key.xlsx")
    return score(key, from_dataroom(store.ws), tolerance=0.001)["totals"]


# --- recording --------------------------------------------------------------------------------------------------------


def record(project: str, model: ChatModel, out: Path, work: Path) -> dict[str, Any]:
    """The project's files read by `model` (a file `work`'s store holds a reading of by this reader is not read again)
    and written to `out`/<project>. Nothing is written unless every file was read. Returns the manifest."""
    run_id = f"{project}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%f')}"     # a new project each time: see `reading_for`
    store = room(project, "loose", work, run_id)
    run = _stages(store, ["read", "extract"], lambda agent: model if agent == "A8" else None)
    if run["state"] != "done":
        why = (run.get("pause") or {}).get("said") or run.get("error")
        raise RuntimeError(f"{project}: the run ended {run['state']}: {why}. What was read is kept in {work}; run again "
                           "to go on from there")
    if left := unread(store):
        raise RuntimeError(f"{project}: {len(left)} files were not read; run again to read them: {left}")
    readings = ReadingStore(store.ws)
    used = {f.sha256: (f, r) for f in store.files() if (r := readings.used(f.sha256, run_id)) is not None}
    folder = out / project
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):                     # a recording replaces the one before it, whole
        old.unlink()
    for sha, (f, reading) in sorted(used.items()):
        (folder / f"{sha}.json").write_text(reading.model_dump_json(indent=1) + "\n", encoding="utf-8")
        if f.ocr_pages:
            (folder / f"{sha}.doc.json").write_text(store.doc(sha).model_dump_json() + "\n",     # type: ignore[union-attr]
                                                    encoding="utf-8")
    manifest = {
        "schema": SCHEMA, "project": project, "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "provider": model.provider, "model": model.model,
        "reader_versions": sorted({r.reader.reader_version for _f, r in used.values()}),
        "calls": sum(r.calls for _f, r in used.values()),
        "cost_usd": round(sum(r.cost_usd for _f, r in used.values()), 4),
        "files": {sha: {"name": f.name, "calls": r.calls, "cost_usd": round(r.cost_usd, 4),
                        "models": list(r.reader.models)} for sha, (f, r) in sorted(used.items())},
    }
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def estimate_project(project: str, model_id: str) -> dict[str, Any]:
    """The room's own estimate of reading the project once (`cost.estimate`), after the read stage; no model is asked."""
    from modeler_project.dataroom.cdisc import describe_room

    with tempfile.TemporaryDirectory() as tmp:
        store = room(project, "loose", Path(tmp), "estimate")
        _stages(store, ["read"], lambda agent: None)
        describe_room(store)                              # datasets code describes are not read by a model
        files = files_to_do(store)
        conversations = reader_conversations(store, files)
        got = estimate(files, {"A8": ("anthropic", model_id)}, {"anthropic"}, pool_files=0, reading=conversations)
    return got | {"conversations_low": sum(c[0] for c in conversations.values()),
                  "conversations_high": sum(c[1] for c in conversations.values())}


def _paid_model(model_id: str, cap: float) -> ChatModel:
    """Claude behind a hard cap: no call is made once `cap` dollars are spent."""
    env = {"MODELER_LLM_PROVIDER": "anthropic", "MODELER_LLM_MODEL": model_id, "MODELER_LLM_TIMEOUT_S": "600",
           "ANTHROPIC_API_KEY": os.environ.get("ANTHROPIC_API_KEY", "")}
    budget = SpendBudget(run_cap=cap, month_cap=None)
    if not env["ANTHROPIC_API_KEY"] and os.environ.get("MODELER_MASTER_KEY"):
        from modeler_api import platform_settings

        read_root = os.environ["MODELER_READ_ROOT"]
        key = platform_settings.KeyStore(read_root, os.environ["MODELER_MASTER_KEY"]).active("anthropic")
        if key is None:
            sys.exit("Admin → Keys has no active anthropic key")
        env["ANTHROPIC_API_KEY"] = key["key"]
        ledger = platform_settings.PaidSpend(read_root)
        budget = SpendBudget(
            run_cap=cap, month_cap=platform_settings.PaidCaps(read_root).current()["month_usd"],
            month_spent=ledger.month_usd,
            record=lambda row: ledger.record(row | {"run_id": "record-readings", "tenant_id": "_platform",
                                                    "project_id": "record-readings"}))
    if not env["ANTHROPIC_API_KEY"]:
        sys.exit("no key: set ANTHROPIC_API_KEY (or MODELER_READ_ROOT and MODELER_MASTER_KEY on the server)")
    return guard_paid(chat_model_from_env(env), budget, {"anthropic"}, "A8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--project", action="append", choices=PROJECTS, help="default: all five")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--yes", action="store_true", help="call the paid model (without it: the estimate only)")
    parser.add_argument("--cap", type=float, help="the most it may spend, in dollars (needed with --yes)")
    parser.add_argument("--out", type=Path, default=FIXTURES)
    parser.add_argument("--work", type=Path, default=Path("~/.cache/modeler-readings"))
    args = parser.parse_args(argv)
    if args.yes and not args.cap:
        parser.error("--yes needs --cap: the most it may spend, in dollars")
    projects = args.project or list(PROJECTS)

    low = high = 0.0
    for project in projects:
        got = estimate_project(project, args.model)
        low, high = low + got["usd_low"], high + got["usd_high"]
        print(f"{project}: {got['files']} files to read, {got['conversations_low']}-{got['conversations_high']} "
              f"conversations, about ${got['usd_low']:.2f} to ${got['usd_high']:.2f} on {args.model}")
    print(f"estimate for {len(projects)} projects: ${low:.2f} to ${high:.2f} (not calibrated: no first reading has been "
          "measured on a real model)")
    if not args.yes:
        print("nothing was called. To record: add --yes --cap <dollars>")
        return 0

    work = args.work.expanduser()
    model = _paid_model(args.model, args.cap)
    total = 0.0
    for project in projects:
        manifest = record(project, model, args.out, work)
        total += manifest["cost_usd"]
        print(f"{project}: recorded {len(manifest['files'])} readings, {manifest['calls']} calls, "
              f"${manifest['cost_usd']:.2f}")
        with tempfile.TemporaryDirectory() as tmp:
            store, run, asked = replay(project, "zip", Path(tmp), args.out)
            if run["state"] != "done":
                print(f"  replay FAILED: {run['error']}")
                continue
            facts, tables = fact_score(project, store), table_score(project, store)
            print(f"  replayed with {asked.calls} model calls; facts: {facts.found} found, {len(facts.wrong)} wrong, "
                  f"{len(facts.missing)} missing, {len(facts.flagged)} flagged; tables: "
                  f"{tables['found'] + tables['found_rounded']} of {tables['key_rows']} key rows found")
            for kind in ("wrong", "missing", "flagged"):
                for line in getattr(facts, kind):
                    print(f"    {kind}: {line}")
    print(f"spent about ${total:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
