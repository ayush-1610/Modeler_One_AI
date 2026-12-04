"""The Data room's calibration run (plan 2026-11-24 §2.3; the owner's decision D2): ONE run of every Data room agent on
the made-up Exampleamide delivery (`modeler_project.dataroom.synthetic`: 10 files, software test data, never client
data, so no client permission is needed, D6), on the models of one preset, behind a hard cap. It prints what the run
cost and how many of the delivery's 60 values it got right, against the hand-written answers (`synthetic.score_room`).

On the server, after the Claude key is added and made active in Admin → Keys:

    bash deploy/server/calibrate_dataroom.sh                     # the "Claude demo" preset, capped at $5.50
    bash deploy/server/calibrate_dataroom.sh --dry               # what it would run, and the estimate; no call
    bash deploy/server/calibrate_dataroom.sh --again <run folder>   # the same delivery again, as a new project of that
                                                                    # run's store: the answers are reused (no model call)

Options: --preset claude-demo | claude-opus | in-house | free (the admin console's presets), --cap USD (the run's hard
cap; default 5.5, but with --again $0), --out DIR (the folder each run's own folder goes in; default the platform
folder's calibration/), --dry, --show FOLDER (print what a finished run's room holds), --again FOLDER (as above). With
--again the preset is the first run's (from its report.json; --preset is not read), --out does not apply (the second run's
folder goes inside the first run's) and --cap defaults to $0, so an answer that is not in the cache stops the run (a paid call
is made only when --cap is passed).

The key comes from the platform's key store (what Admin → Keys writes; MODELER_READ_ROOT and MODELER_MASTER_KEY, as the
server's scripts set them). The in-house model, when Keys has no entry for it, runs on the server's own settings
(LITELLM_BASE and LITELLM_KEY in the secrets file, as the agents do without a console setting).

At the end it also prints phase 0's baseline for the run (plan 2026-11-28: per stage the calls, the models' time, the
tokens, the share read from the prompt cache, what was spent and the cost as if on Claude Opus 5.5) and saves it as
`baseline.json` beside `report.json`. Each paid call is priced at list prices and recorded on the platform's paid ledger, so the
month's cap (Admin → Limits) counts this run; the run stops before a call once the cap is reached (the call that
crosses it finishes). The question card is confirmed as the model drafted it, so what the model proposed is what the
rest of the run uses. Nothing is written into any project: the run's store is a folder beside the report (`run/`;
with --again, the first run's `run/`).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from modeler_agents.dataroom import run_room
from modeler_agents.llm import chat_model_from_env
from modeler_agents.spend import SpendBudget, guard_paid
from modeler_agents.usage_report import _deliveries_table, deliveries, estimate_delivery_usd
from modeler_api import platform_settings
from modeler_project import FileProjectStore, Workspace
from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import delivery, score_room, seed
from modeler_project.store import resolve_root

AGENTS = ("A6", "A7", "A8", "A9", "A10")


def _models(preset_id: str, read_root: str, master_key: str) -> dict[str, tuple[str, dict[str, str]]]:
    """Each Data room agent's (label, configuration) for the preset, with the active key of its provider."""
    preset = next((p for p in platform_settings.PRESETS if p["id"] == preset_id), None)
    if preset is None:
        sys.exit(f"no preset {preset_id!r}: one of {', '.join(p['id'] for p in platform_settings.PRESETS)}")
    keys = platform_settings.KeyStore(read_root, master_key)
    out = {}
    for agent in AGENTS:
        provider, model, effort, fallback = preset["agents"][agent]
        key = keys.active(provider)
        if key is None and provider == "litellm" and os.environ.get("LITELLM_BASE"):
            # the in-house model as the server's agents reach it without a console setting (the secrets file)
            key = {"base_url": os.environ["LITELLM_BASE"], "key": os.environ.get("LITELLM_KEY", "")}
        if key is None:
            where = " (or LITELLM_BASE and LITELLM_KEY in the secrets file)" if provider == "litellm" else ""
            sys.exit(f"{agent} runs on {provider}, and Admin → Keys has no active {provider} key{where}: add one and make "
                     "it active")
        setting = {"provider": provider, "model": model, "effort": effort, "fallback": fallback}
        out[agent] = (f"{provider}/{model}", platform_settings.setting_env(setting, key) | {"MODELER_LLM_TIMEOUT_S": "600"})
    return out


def _room(root: Path, fill, project: str = "calibration") -> DataRoomStore:
    store = DataRoomStore(Workspace(FileProjectStore(root), "t1", project))
    for name, data in delivery().items():
        store.add_upload(name, data, by="user:calibration")
    if fill is not None:
        read_uploads(store, use_ocr=False, workers=1)
        fill(store)
    return store


BASELINE = "Nemotron Ultra on the same delivery, 2026-11-24 (free): 58 OK, 1 wrong, 1 missing of 60"


def accuracy(scored: list) -> list[str]:
    """The score as lines: the count, then each value not right."""
    counts = Counter(status for status, *_ in scored)
    head = (f"ACCURACY {counts['OK']} of {len(scored)} right, {counts['WRONG']} wrong, {counts['MISSING']} missing "
            f"({BASELINE})")
    return [head] + [f"  {s:8s} {what}: expected {str(k)[:60]}, got {str(g)[:60]}" for s, what, k, g in scored if s != "OK"]


def holds(store: DataRoomStore) -> list[str]:
    """What the run's room holds, as lines: the studies, dissolution and f2 it built, what the extractor answered per file
    and the problems code found. A low score then shows whether the model found nothing or found it under another name
    (the in-house run of 2026-11-29: 8 of 60, the study EX-01 not found)."""
    view = room_view(store)
    studies = "; ".join(f"{s.study_id!r} ({len(s.sets)} sets, {len(s.exposures)} exposures, {len(s.facts)} facts)"
                        for s in view.studies) or "none"
    dissolution = ", ".join(f"{d.batch!r} pH {d.ph:g}" if d.ph is not None else repr(d.batch) for d in view.dissolution)
    problems = Counter(p.code for p in view.problems)
    lines = [f"ROOM HOLDS studies: {studies}", (f"  dissolution: {dissolution or 'none'}; f2: {len(view.f2)}; "
                                                f"substance values: {len(view.substance)}; solubility rows: "
                                                f"{len(view.solubility)}")]
    for f in store.files():
        got = store.extraction(f.sha256)
        if f.duplicate_of or got is None:
            continue
        answer, agent = got
        lines.append(f"  {f.path}: {len(answer.tables)} tables, {len(answer.facts)} facts, {len(answer.not_found)} not "
                     f"found ({agent.get('model', '?')})")
    notes = store.stage_notes("extract")
    lines += [f"  extract note: {n[:160]}" for n in notes[:5]]
    lines.append("  problems: " + (", ".join(f"{code} {n}" for code, n in problems.most_common()) or "none"))
    lines += [f"    {p.code}: {p.message[:140]}" for p in view.problems[:8]]
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--preset", default="claude-demo")
    parser.add_argument("--cap", type=float, default=None,
                        help="the run's hard cap in USD (default 5.5; with --again the default is 0, so a cache miss stops the "
                             "run: pass --cap to allow paid calls)")
    parser.add_argument("--out", default="")
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--show", default="", help="a finished run's folder: print what its room holds, then stop")
    parser.add_argument("--again", default=None, help="a finished run's folder: run its delivery again as a new project of the "
                                                      "same store and tenant, to show the answers are reused (no model call). "
                                                      "The preset is the first run's (its report.json), --out does not apply, "
                                                      "--cap defaults to $0 (a cache miss stops the run; "
                                                      "pass --cap to allow paid calls)")
    args = parser.parse_args()
    first_dir = Path(args.again) if args.again is not None and args.again != "" else None
    if args.again == "":
        sys.exit("--again needs a finished run's folder (an empty value was given)")
    if first_dir is not None:
        if args.dry or args.show:
            sys.exit("--again runs alone: one at a time, not with --dry or --show")
        if not (first_dir / "report.json").is_file() or not (first_dir / "run").is_dir():
            sys.exit(f"no finished calibration run in {first_dir} (it needs a report.json and a run/ folder)")
        try:
            first_report = json.loads((first_dir / "report.json").read_text())
            first_preset = first_report["preset"]
        except (ValueError, KeyError, TypeError):      # not JSON, not an object, or no preset
            sys.exit(f"no finished calibration run in {first_dir}: its report.json is damaged or has no preset")
        if "again_of" in first_report:
            sys.exit(f"no finished calibration run in {first_dir}: it is a second run (again-*); point --again at the first "
                     f"run's folder, {first_report['again_of']}")
        args.preset = first_preset
        first_score = first_report.get("score") or {}
        first_score = {"OK": first_score.get("OK", "?"), "of": first_score.get("of", "?")}
    if args.show:
        # the finished run's room assembled and scored by this code: a change to the room's code is measured on the
        # answers already recorded, with no model call
        import tempfile

        try:
            shown = json.loads((Path(args.show) / "report.json").read_text())
        except (OSError, ValueError):
            shown = None
        shown_dir = Path(args.show)
        store_root, project = shown_dir / "run", "calibration"
        second = isinstance(shown, dict) and "again_of" in shown
        if second:
            # a second run lives inside its first run's folder (--again) and answers from that folder's store, as its own
            # project; found beside it, not by the recorded path, so a copied tree still works
            store_root, project = shown_dir.resolve().parent / "run", shown_dir.resolve().name
            if not store_root.is_dir():
                sys.exit(f"{args.show} is a second run's folder (again-*): its first run's store {store_root} is not there")
        store = DataRoomStore(Workspace(FileProjectStore(store_root), "t1", project))
        if second and not store.files():
            # a renamed again-* folder: the store is there, but holds no project of the folder's name
            sys.exit(f"{args.show} is a second run's folder (again-*): its project {project} is not in the first run's "
                     f"store {store_root}")
        with tempfile.TemporaryDirectory() as tmp:
            key = room_view(_room(Path(tmp) / "key", lambda s: seed(s, confirmed=True)))
        print("\n".join([*accuracy(score_room(room_view(store), key)), *holds(store)]))
        return
    read_root, master_key = os.environ.get("MODELER_READ_ROOT", ""), os.environ.get("MODELER_MASTER_KEY", "")
    if not read_root:
        sys.exit("MODELER_READ_ROOT is not set: run it through deploy/server/calibrate_dataroom.sh")

    cap = args.cap if args.cap is not None else (0.0 if first_dir else 5.5)
    models = _models(args.preset, read_root, master_key)
    estimate = estimate_delivery_usd({a: label.split("/", 1)[1] for a, (label, _env) in models.items()})
    caps = platform_settings.PaidCaps(read_root).current()
    ledger = platform_settings.PaidSpend(read_root)
    print(f"preset {args.preset}: " + ", ".join(f"{a} {label}" for a, (label, _e) in models.items()))
    print(f"estimate ${estimate:.2f} (a ten-file delivery); run cap ${cap:g}; this month's paid spend "
          f"${ledger.month_usd():.2f} of ${caps['month_usd']:g}")
    if args.dry:
        return

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    # a first run gets a fresh folder, so it never starts from another's answers; --again is the exception (next comment)
    parent = Path(args.out) if args.out else resolve_root(read_root) / platform_settings.FOLDER / "calibration"
    # --again: the same store root and tenant, so the answer cache the first run filled is hit, but a new project
    project = f"again-{stamp}" if first_dir else "calibration"
    out = first_dir / project if first_dir else parent / f"{stamp}-{args.preset}"
    store_root = (first_dir if first_dir else out) / "run"
    if first_dir and out.exists():
        sys.exit(f"a second run already started this second in {out}: run --again again")
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    run_id = project if first_dir else f"calibration-{stamp}"

    def record(row: dict) -> None:
        rows.append(row)
        ledger.record(row | {"run_id": run_id, "tenant_id": "_platform", "project_id": project})

    budget = SpendBudget(run_cap=cap, month_cap=caps["month_usd"], month_spent=ledger.month_usd, record=record)
    chats = {a: guard_paid(chat_model_from_env(env), budget, platform_settings.PAID_PROVIDERS, a)
             for a, (_label, env) in models.items()}
    store = _room(store_root, None, project)
    log: list[dict] = []

    def stage(names: list[str], label: str = "") -> dict:
        started = time.time()
        doc = run_room(store, chat_for=lambda agent: chats.get(agent), actor="user:calibration", stages=names,
                       use_ocr=False, workers=2, run_id=run_id)
        # a model that could not answer (a rate limit, a timeout): wait as the app does (10, 20, 40 min), then go on with
        # the same run; a reached cap is never waited out
        while doc.get("state") == "paused" and (pause := doc.get("pause") or {}).get("reason") == "provider_unavailable" \
                and pause.get("resume_at"):
            wait = max(0.0, (datetime.fromisoformat(pause["resume_at"]) - datetime.now(UTC)).total_seconds())
            print(f"  waiting {wait / 60:.0f} min: {pause.get('said', '')}", flush=True)
            time.sleep(wait)
            doc = run_room(store, chat_for=lambda agent: chats.get(agent), actor="user:calibration", resume="now")
        for s in doc["stages"]:
            if s["state"] != "skipped":
                line = {"stage": label or s["id"], "state": s["state"], "done": s["done"], "total": s["total"],
                        "seconds": round(time.time() - started, 1), "usd_so_far": round(budget.run_spent, 4),
                        "note": s["note"]}
                log.append(line)
                print(f"  {line['stage']:9s} {s['state']:8s} {s['done']}/{s['total']}  {line['seconds']:.0f} s  "
                      f"${budget.run_spent:.2f} so far", flush=True)
        if doc.get("state") == "paused":
            print(f"  PAUSED: {(doc.get('pause') or {}).get('said', '')}", flush=True)
        return doc

    began = time.time()
    stage(["read"])
    stage(["question"])
    card, _ = store.question()
    if card is not None:
        store.set_question(card, by="user:calibration", confirmed=True, reason="confirmed as drafted (calibration)")
    stage(["triage"])
    stage(["extract"])
    if store.stage_notes("extract"):
        stage(["extract"], label="extract (again, the files with no answer)")
    stage(["check"])
    stage(["write"])

    key = room_view(_room(out / "key", lambda s: seed(s, confirmed=True)))
    scored = score_room(room_view(store), key)
    counts = Counter(status for status, *_ in scored)
    by_agent: dict[str, Counter] = {}
    for row in rows:
        tally = by_agent.setdefault(f"{row['agent']} {row['model']}", Counter())
        tally.update({k: row[k] for k in ("input_tokens", "output_tokens", "cache_write", "cache_read", "usd")}, calls=1)
    report = {"preset": args.preset, "models": {a: label for a, (label, _e) in models.items()}, "estimate_usd": estimate,
              "cap_usd": cap, "usd": round(budget.run_spent, 4), "minutes": round((time.time() - began) / 60, 1),
              "score": {"OK": counts["OK"], "WRONG": counts["WRONG"], "MISSING": counts["MISSING"], "of": len(scored)},
              "baseline": BASELINE,
              "rows": [{"status": s, "what": w, "key": str(k), "got": str(g)} for s, w, k, g in scored],
              "by_agent": {k: dict(v) for k, v in by_agent.items()}, "stages": log, "calls": rows}
    delivered: list[dict] | None = None     # the usage report's rows, read once, from the room's own records
    if first_dir:
        delivered = deliveries(store_root)      # only --again needs them before its report (its calls)
        # "calls" is the model calls of each project's run (the usage report), the paid rows move to "paid_calls"
        made = {p: sum(r["total"]["calls"] for r in delivered if r["project"] == p) for p in ("calibration", project)}
        report |= {"again_of": str(first_dir.resolve()), "calls": {"first": made["calibration"], "again": made[project]},
                   "paid_calls": rows}
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str))

    print(f"\nCOST ${budget.run_spent:.2f} (estimate ${estimate:.2f}, cap ${cap:g}) over {len(rows)} paid calls, "
          f"{report['minutes']} min")
    for name, t in sorted(by_agent.items()):
        print(f"  {name:28s} {t['calls']:3d} calls  in {t['input_tokens']:>9,}  out {t['output_tokens']:>7,}  "
              f"cache read {t['cache_read']:>9,}  ${t['usd']:.2f}")
    print("\n".join(accuracy(scored)))
    print("\n".join(holds(store)))
    print(f"report: {out / 'report.json'}")
    if delivered is None:
        delivered = deliveries(store_root)

    # phase 0's baseline (plan 2026-11-28): the same run read back from its own records, as the server's report reads
    # every project's (`usage_report --deliveries`)
    rows = [r for r in delivered if r["project"] == project]
    (out / "baseline.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False, default=str))
    print("\n" + _deliveries_table(rows))
    print(f"baseline: {out / 'baseline.json'}")
    if first_dir:
        print(f"\nREUSE the second run made {report['calls']['again']} model calls (the first made {report['calls']['first']}); "
              f"score {counts['OK']} of {len(scored)} (the first {first_score['OK']} of {first_score['of']})")


if __name__ == "__main__":
    main()
