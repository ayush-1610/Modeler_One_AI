"""The Data room's run, stage by stage (see the package docstring).

A run ends in one of three states (plan 2026-11-24 §4):
- `done`;
- `failed`: an error in our code, its trace kept. A provider's failure never fails a run;
- `paused`, for a reason that passes, with that reason (`pause.reason`) said in a plain sentence, the stage it stopped
  in and the files of that stage done:
  - `provider_unavailable`: no model of an agent's chain could answer (no answer in time, a rate limit or a quota, the
    service down or refusing its key). It resumes by itself after a rest of 10, then 20, then 40 minutes
    (`pause.resume_at`); a resume that finishes more work starts the rests again at 10. After the third it stays
    paused, and a person resumes it;
  - `budget_cap`: a paid model's cap is reached (`modeler_agents.spend`). It waits for the cap to be raised or the
    agent to be switched to a free model;
  - `no_model`: the agent's model is chosen but cannot be used (no active key, a configuration the console refuses, no
    model this project's files may go to, a model its provider does not serve, a key it refuses, its account's spend
    limit or credit reached, a request it refuses as the model is set up: a 400). It waits for the model or its key to
    be set up; the failure's kind (`pause.kind`: key, model, quota, request) says which;
  - `interrupted`: the server stopped during the run (a deploy, a restart). The API, when it starts again, records the
    run so and resumes it at once (`modeler_api.dataroom_runs.recover`).
  The pause names what blocked it (`pause.blocker`: the agent; the provider and model that last failed, and every
  provider the step tried, when a model was asked). The API resumes a run by itself when its time comes, and at once
  when the administrator changes what blocked it: that agent's model, the key of a provider it tried, or the cap
  (`modeler_api.dataroom_runs`). An agent with no model at all (agents off) is skipped and says so, as before.

`run_room(..., resume="auto" | "now")` resumes a paused run in the same record. The stages finished before the pause are
not run again; the stage it paused in goes on without the files it already did (`attempted`); and every stage skips the
(file × stage) answers already stored. Nothing finished is asked of a model again.
"""

from __future__ import annotations

import traceback
import uuid
from collections.abc import Callable, Sequence
from collections.abc import Set as AbstractSet
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from modeler_agents.llm import QUOTA_WORDS, ChatModel
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.store import DataRoomStore

# (id, what the page says while it runs, the agent that does it or "" for code)
RUN_STAGES: tuple[tuple[str, str, str], ...] = (
    ("read", "Reading the files", ""),
    ("question", "Understanding the question", "A6"),
    ("triage", "Sorting the files", "A7"),
    # each file through its frozen reading, made once per tenant on A8's model (`stages.extract`, plan T79)
    ("extract", "Reading each file against its checklist", "A8"),
    ("check", "Checking every number", "A9"),
    # the slot agents (T14, T16, T39-T41) on A8's model, then the verifier with the public lookups (T15, T38): the
    # candidates the room's review (T17) shows; never the CPF's values (T53, `modeler_agents.slots.stage`)
    ("slots", "Proposing the model's inputs", "A8"),
    ("write", "Putting it together", "A10"),
)
# where a paused run stopped, as the page says it ("Paused at extraction: 7 of 11 files attempted": a file tried counts,
# answered or not; plan 2026-11-28-one-journey P22, the owner's wording)
WHERE = {"read": "reading", "question": "the question", "triage": "sorting", "extract": "extraction",
         "check": "checking", "slots": "the model's inputs",
         "write": "writing"}
PER_FILE = ("triage", "extract", "check")       # the stages that step file by file (each step's note is the file)
REST_MINUTES = (10, 20, 40)                      # the rests before a paused run resumes by itself; then a person does
PauseReason = Literal["provider_unavailable", "budget_cap", "no_model", "interrupted"]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class RunPaused(Exception):
    """The run stops for a reason that passes: it is paused, never failed. `said` is the reason in a plain sentence;
    `detail` the provider's own words, when there are any; `blocker` what blocked it ({agent, provider, model,
    providers}: the agent, the model that last failed and every provider the step tried, when a model was asked), so an
    administrator's change resumes only the runs it unblocks (plan 2026-11-28-one-journey P21; the audit's LLM-04);
    `kind` the failure's kind (`llm.failure_kind`), so a page says what to fix without reading the words."""

    def __init__(self, reason: PauseReason, said: str, detail: str = "", blocker: dict[str, Any] | None = None,
                 kind: str = ""):
        super().__init__(said)
        self.reason, self.said, self.detail, self.blocker, self.kind = reason, said, detail, blocker, kind


#: the failures an administrator fixes (Admin → Keys or Models), which the clock's rests could only repeat
SETUP_KINDS = ("model", "key", "quota", "request")


def blocker(agent: str, on: str = "", tried: Sequence[str] = ()) -> dict[str, Any]:
    """What blocked a step: its agent; the model that failed last as provider and model id ("anthropic/claude-…"); and
    every provider the step tried (`tried`, provider/model ids: a chain's models that could not answer it), so a key made
    active for any of them resumes it, not only the last one's (the review of P21)."""
    provider, _, model = on.partition("/")
    providers = list(dict.fromkeys(t.partition("/")[0] for t in (*tried, on) if t.partition("/")[0]))
    return {"agent": agent, "provider": provider, "model": model, "providers": providers}


def unavailable(label: str, error: str, kind: str = "", *, agent: str = "", on: str = "",
                tried: Sequence[str] = ()) -> RunPaused:
    """No model of a chain could answer one step: the run pauses there. A model the provider does not serve, a key it
    refuses, an account's spend limit or credit reached, or a request it refuses as the model is set up (a 400), will
    not answer on its own later: the run waits for the model or its key to be set up (`no_model`, resumed by an
    administrator's change in Admin → Models or Keys), not for the clock's rests, which could only fail again (found on
    the owner's server, 2026-11-28: a 404 retried at 10, 20 and 40 minutes, then waited). `agent`, `on` (provider/model,
    the model that failed last) and `tried` (every model the step tried) name the blocker; `kind` is kept with it."""
    stuck = blocker(agent, on, tried) if agent else None
    if kind in SETUP_KINDS:
        return RunPaused("no_model", f"{label or 'The AI model'} cannot be used ({_why(error, kind)}).", error, stuck,
                         kind)
    return RunPaused("provider_unavailable", f"{label or 'The AI model'} could not answer ({_why(error, kind)}).", error,
                     stuck, kind)


class _Run:
    """The run's record in the store, written after each step."""

    def __init__(self, store: DataRoomStore, doc: dict[str, Any]):
        self.store = store
        self.doc = doc
        self.save()

    @classmethod
    def new(cls, store: DataRoomStore, stages: Sequence[str], actor: str, run_id: str, params: dict[str, Any]) -> _Run:
        return cls(store, {
            "run_id": run_id, "state": "running", "started_at": _now(), "finished_at": None, "actor": actor, "error": "",
            "params": params, "pause": None, "auto_resumes": 0, "resumes": [],
            "stages": [{"id": sid, "label": label, "agent": agent, "state": "waiting" if sid in stages else "skipped",
                        "done": 0, "total": 0, "note": ""} for sid, label, agent in RUN_STAGES],
            "agents": {}})

    def save(self) -> None:
        self.store.set_run(self.doc)

    def stage(self, sid: str) -> dict[str, Any]:
        return next(s for s in self.doc["stages"] if s["id"] == sid)

    def step(self, sid: str, **update: Any) -> None:
        stage = self.stage(sid)
        finished = update.get("state") == "done" and stage.get("state") != "done"
        if finished or update.get("done", 0) > stage.get("done", 0):
            self.doc["auto_resumes"] = 0          # work finished since the last pause: the rests start again at 10 minutes
        stage.update(update)
        self.save()

    def pause(self, reason: PauseReason, said: str, detail: str = "", blocker: dict[str, Any] | None = None,
              kind: str = "") -> None:
        stage = next((s for s in self.doc["stages"] if s["state"] == "running"), None)
        if stage is not None:
            stage["state"] = "paused"
        tries = int(self.doc.get("auto_resumes") or 0)
        rest = REST_MINUTES[tries] if reason == "provider_unavailable" and tries < len(REST_MINUTES) else None
        now = datetime.now(UTC)
        self.doc["state"] = "paused"
        self.doc["pause"] = {
            "reason": reason, "said": said, "detail": detail[:600], "stage": stage["id"] if stage else "",
            "where": WHERE.get(stage["id"], stage["id"]) if stage else "", "per_file": bool(stage and stage["id"] in PER_FILE),
            "done": int(stage.get("done") or 0) if stage else 0, "total": int(stage.get("total") or 0) if stage else 0,
            "at": now.isoformat(timespec="seconds"),
            "resume_at": (now + timedelta(minutes=rest)).isoformat(timespec="seconds") if rest else None,
            "blocker": blocker, "kind": kind}


def _resumed(store: DataRoomStore, by: str, how: str) -> tuple[_Run, str] | None:
    """The paused run, running again in its own record, and the stage it stopped in (None when it is not paused)."""
    doc = store.run()
    if doc.get("state") != "paused":
        return None
    pause = doc.get("pause") or {}
    where = str(pause.get("stage") or "")
    for s in doc.get("stages", []):
        if s["state"] == "paused":
            s["state"] = "waiting"
    # a resume by the clock counts towards the rests; a person's, or one an administrator's change made, starts them again
    tries = int(doc.get("auto_resumes") or 0) + 1 if how == "auto" else 0
    doc.update(state="running", error="", finished_at=None, pause=None, auto_resumes=tries)
    doc.setdefault("resumes", []).append({"at": _now(), "by": by, "how": how, "stage": where, "reason": pause.get("reason")})
    store.audit(actor=by, action="dataroom.run.resume", resource_id="run",
                after={"how": how, "stage": where, "reason": pause.get("reason"), "run_id": doc.get("run_id"),
                       "blocker": pause.get("blocker")})
    return _Run(store, doc), where


def _why(error: str, kind: str = "") -> str:
    """A switch's or a pause's reason in a few plain words: the failure's kind first (`llm.failure_kind`), its wording
    only for an error that carries none (the audit, 2026-11-28, LLM-03: the Claude API's "refused the key (401)" read
    "its service did not answer")."""
    e = error.lower()
    if kind == "key" or any(w in e for w in ("rejected the key", "refused the key", "refused the credentials")):
        return "its key was refused"
    if kind == "model" or "does not serve" in e:
        return "its provider does not serve the model named in Admin → Models"
    if kind == "quota" or any(w in e for w in QUOTA_WORDS):
        return "its account's spend limit or credit at its provider was reached"
    if kind == "refusal" or "declined the request" in e:
        return "the model declined the request"
    if "no answer within" in e or "timed out" in e:
        return "no answer in time"
    if "daily limit" in e or "per day" in e:
        return "its daily limit was spent"
    if "429" in e or "rate limit" in e or "too many requests" in e:
        return "too many requests: its rate limit was reached"
    if "quota" in e or "insufficient" in e or "credit balance" in e:
        return "its quota was spent"
    if kind == "request" or "refused the request (400)" in e or "refused the request: http 400" in e:
        return "its provider refused the request as the model is set up in Admin → Models"
    if "longer than" in e or "context window" in e:
        return "the request was too long for it"
    if "resting" in e:
        return "it failed a moment ago"
    return "its service did not answer"


SECOND = "reader_second"      # the agent whose model reads the required items a second time (Admin → Models; plan T79)


def _agent_model(chat_for: Callable[[str], ChatModel | str | None], agent: str) -> ChatModel | None:
    """The model of an agent the reader asks while a file is read, when it is read; None when the agent has none. One
    chosen that cannot be used pauses the run until it is set up, as any agent's does."""
    got = chat_for(agent)
    if isinstance(got, str):
        raise RunPaused("no_model", f"{agent}'s model cannot be used: {got.rstrip('.')}.", got, blocker(agent))
    return got


def _second(chat_for: Callable[[str], ChatModel | str | None]) -> ChatModel | None:
    """The second reading's model (`checklist_reader.second_reading`): the `reader_second` agent's; None when it has
    none (the reader's own model reads them again, in a conversation of its own)."""
    return _agent_model(chat_for, SECOND)


def note_about(note: str, paths: set[str]) -> bool:
    """Whether a stage's note is about one of `paths` (an agent's "path: no answer (…)", code's "path, …")."""
    return any(note.startswith((f"{p}: ", f"{p}, ")) for p in paths)


def run_room(store: DataRoomStore, *, chat_for: Callable[[str], ChatModel | str | None], actor: str,
             stages: Sequence[str] | None = None, redo: Sequence[str] = (), use_ocr: bool = True,
             workers: int | None = None, files: Sequence[str] | None = None,
             focus_chars: int | None = None, resume: Literal["auto", "now"] | None = None,
             run_id: str | None = None, withheld: Callable[[], AbstractSet[str]] | None = None,
             verify: Callable[[DataRoomStore], str] | None = None, reread: bool = False) -> dict[str, Any]:
    """Run the Data room's stages in order and return the run's record (also in `store.run()`). `files` limits the
    agents' per-file stages (triage, extract, check) to those paths (a file added later, one to read again).
    `focus_chars` is the page budget an agent gets up front (default `stages.FOCUS_CHARS`; less for a model with a small
    per-request limit, such as GroqCloud's free tier).

    `resume`: go on with the paused run in the store, with the stages, files and redo it was started with (the record
    unchanged when it is not paused): "auto" when the clock resumes it, "now" when a person or an administrator's change
    does; `actor` is who resumed it. `run_id`: the new run's id (the paid spend's ledger names it); a new one when none.
    `withheld` and `verify` are the slot stage's (`slots.stage.fill_slots`): the sha256s of the files D-15 withholds now,
    and the verifier with the public lookups; the API passes both (T53). `reread`: the extraction reads its files anew,
    beside the readings the project uses (a person's "re-read", plan T80; a resumed run keeps it)."""
    from modeler_agents.dataroom import stages as agent_stages
    from modeler_agents.slots.stage import fill_slots
    from modeler_agents.spend import BudgetCapReached

    paused_at, stage_agent = "", ""                       # stage_agent: the agent of the stage under way
    if resume:
        got = _resumed(store, actor, resume)
        if got is None:
            return store.run()
        run, paused_at = got
        params = run.doc.get("params") or {}
        wanted = list(params.get("stages") or [sid for sid, _l, _a in RUN_STAGES])
        # a run recorded before a stage was added (the slot stage, T53) goes on with the stages it was started with
        wanted = [sid for sid in wanted if any(s["id"] == sid for s in run.doc.get("stages", []))]
        redo, files = list(params.get("redo") or []), list(params.get("files") or []) or None
        reread = bool(params.get("reread"))
        focus_chars, use_ocr = params.get("focus_chars"), bool(params.get("use_ocr", use_ocr))
        actor = str(run.doc.get("actor") or actor)          # the stages' work stays the run's starter's
    else:
        wanted = list(stages) if stages is not None else [sid for sid, _l, _a in RUN_STAGES]
        params = {"stages": wanted, "redo": list(redo), "files": list(files or []), "focus_chars": focus_chars,
                  "use_ocr": use_ocr, **({"reread": True} if reread else {})}
        run = _Run.new(store, wanted, actor, run_id or uuid.uuid4().hex[:12], params)
        # who started which stages on which files, on the project's audit chain (the governance review, 2026-11-22)
        store.audit(actor=actor, action="dataroom.run.start", resource_id="run",
                    after={"stages": wanted, "files": list(files or []), "redo": list(redo), "run_id": run.doc["run_id"]})
    try:
        for sid, _label, agent in RUN_STAGES:
            if sid not in wanted or run.stage(sid)["state"] in ("done", "skipped"):    # finished before a pause
                continue
            only: set[str] | None = set(files) if files else None
            base = 0
            before: list[str] = []
            if sid == paused_at:
                # where a resumed run goes on: the files this stage already did are not done again, even with `redo`
                base = int(run.stage(sid).get("done") or 0)
                if attempted := set(run.stage(sid).get("attempted") or ()):
                    only = (only if only is not None else {f.path for f in store.files()}) - attempted
                    # what those files could not do before the pause stays in the stage's notes, beside what the rest
                    # cannot do now (P22's review: the resumed stage wrote its notes in their place); the stage keeps
                    # them in its notes from its start, so a restart in the middle of it loses none (P22's second review)
                    before = [n for n in store.stage_notes(sid) if note_about(n, attempted)]
            run.step(sid, state="running")
            if sid == "read":
                # its own name: `files` is the caller's filter of the agents' stages, which the files read must not replace
                read = read_uploads(store, use_ocr=use_ocr, workers=workers,
                                    progress=lambda done, total, path: run.step("read", done=done, total=total, note=path))
                run.step("read", state="done", done=len(read), total=len(read),
                         note=f"{len(read)} files, {sum(len(f.ocr_pages) for f in read)} scanned pages read by OCR")
                continue
            model = chat_for(agent)
            if model is None:                                # agents off, or this one switched off: skipped, as before
                run.step(sid, state="skipped", note=f"no AI model is set up for {agent}: the admin console sets one")
                continue
            if isinstance(model, str):                       # one chosen that cannot be used: wait for it to be set up
                raise RunPaused("no_model", f"{agent}'s model cannot be used: {model.rstrip('.')}.", model, blocker(agent))
            stage_agent = agent
            run.doc["agents"][agent] = f"{model.provider}/{model.model}"

            # the slot stage counts its blocks from the first on a resume too (`already` keeps those done)
            def step(done: int, total: int, note: str = "", _sid: str = sid, _base: int = 0 if sid == "slots" else base) -> None:
                if _sid in PER_FILE and note and done:       # the file just done: a resumed stage does not do it again
                    run.stage(_sid).setdefault("attempted", []).append(note)
                run.step(_sid, done=_base + done, total=_base + total, note=note)

            stage_fn = fill_slots if sid == "slots" else getattr(agent_stages, sid)
            extra: dict[str, Any] = {"withheld": withheld, "verify": verify, "already": base} if sid == "slots" else {}
            if sid == "extract":           # asked for only when a file is read now: a frozen one needs no second model
                extra["second"] = lambda: _second(chat_for)
                extra["checker"] = lambda: _agent_model(chat_for, "A9")      # A9 checks each reading as it is made (T80)
                if reread:
                    extra["again"] = True
            note = stage_fn(store, model, actor=actor, redo=sid in redo, only=only,
                            focus_chars=focus_chars or agent_stages.FOCUS_CHARS, step=step,
                            **({"keep": before} if before else {}), **extra)
            note = note or run.stage(sid)["note"]
            if unanswered := sum(1 for n in before if ": no answer (" in n):
                note += f"; {unanswered} {'file' if unanswered == 1 else 'files'} tried before the pause gave no answer"
            if broken := sum(1 for n in before if ": could not be read (" in n):
                note += f"; {broken} {'file' if broken == 1 else 'files'} tried before the pause could not be read"
            switches = getattr(model, "switches", [])
            if switches:
                # said where the run is shown (the governance review: the switch is told, with what went where)
                run.doc["agents"][agent] = " then ".join(dict.fromkeys([switches[0]["from"], *(x["to"] for x in switches)]))
                said = dict.fromkeys(f"{x['from']} could not answer ({_why(x['why'], x.get('kind', ''))}): went on "
                                     f"with {x['to']}" for x in switches)
                note += "; " + "; ".join(said)
            run.step(sid, state="done", note=note)
        run.doc["state"] = "done"
    except RunPaused as exc:
        run.pause(exc.reason, exc.said, exc.detail, exc.blocker, exc.kind)
    except BudgetCapReached as exc:
        # the paid agent the cap stopped, so an agent's model change resumes only the cap's run that agent was paused in
        # (the review of P21); a cap change resumes all
        run.pause("budget_cap", exc.said[:1].upper() + exc.said[1:] + ".", str(exc),
                  blocker(getattr(exc, "agent", "") or stage_agent))
    except Exception as exc:  # noqa: BLE001 - a failed run is recorded with its reason, never left "running"
        run.doc["state"] = "failed"
        run.doc["error"] = f"{type(exc).__name__}: {exc}"
        run.doc["trace"] = traceback.format_exc()[-4000:]
        for s in run.doc["stages"]:
            if s["state"] == "running":
                s["state"] = "failed"
    run.doc["finished_at"] = None if run.doc["state"] == "paused" else _now()
    run.save()
    store.append_run({k: run.doc.get(k) for k in ("run_id", "started_at", "finished_at", "state", "actor", "agents", "error")}
                     | {"pause": run.doc.get("pause"),
                        "stages": [{k: s.get(k) for k in ("id", "state", "done", "total", "note")} for s in run.doc["stages"]]})
    return run.doc
