"use client";

// The delivery's way in (plan 2026-11-21 v2 §5 step 2): a drop zone for many files or a zip, the Run button, and the run's
// progress, stage by stage, with live counts and each stage's note ("Reading the files · 12 of 48 · Part D/Synopsis.pdf").
// A run that stops for a reason that passes is paused, not failed (plan 2026-11-24 §4): the page says where and why, when
// it goes on by itself, and offers Resume now. Before a run on a paid model it says what the run should cost, and asks once;
// when the cost cannot be estimated it asks whether to start anyway (UX-08, R07), never starting without the question.

import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { send, upload, type Schema } from "@/lib/api";
import { baseName, setupWaitsFor, when, type Run } from "@/lib/dataroom";
import { estimateGate } from "@/lib/estimate";
import { fetchResource, put, readAgain, useMutation } from "@/lib/hooks";

import { ESTIMATE, RESUME, RUN, UPLOADS } from "./acts";
import { Icon } from "@/components/kit/icons";

type Estimate = Schema<"RoomRunEstimate">;
type Pause = NonNullable<Run["pause"]>;
// what the run asks before it starts: the cost when it was estimated, else that it is not known (and why)
type Ask = { gate: "ask-known"; estimate: Estimate } | { gate: "ask-unknown"; why: string | null };

const MARK: Record<Run["stages"][number]["state"], string> = {
  waiting: "○", running: "◌", done: "✓", skipped: "–", failed: "✕", paused: "‖",
};
const STATE: Record<Run["stages"][number]["state"], string> = {
  waiting: "waiting", running: "running", done: "done", skipped: "skipped", failed: "failed", paused: "paused",
};

const dollars = (n: number) => `$${n.toFixed(2)}`;
// the viewer's own time, with its zone named, so two people in different zones read the same moment
const clock = (iso: string) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
const lowerFirst = (text: string) => text.charAt(0).toLowerCase() + text.slice(1);

/** A finished run in one line: what was read, the files it left unread (a run goes on past them, T95) and what waits (the
 *  steps open on a click). */
function summary(run: Run): string {
  const read = run.stages.find((s) => s.id === "read");
  const extract = run.stages.find((s) => s.id === "extract");
  const unread = extract && /gave no answer|could not be read/.test(extract.note) ? `AI reading: ${extract.note}` : "";
  const skipped = run.stages.filter((s) => s.state === "skipped" && s.note).length;
  return [read?.state === "done" ? read.note : "", unread, skipped ? `${skipped} ${skipped === 1 ? "step waits" : "steps wait"} for an AI model` : "",
          run.finished_at ? `finished ${when(run.finished_at)}` : ""].filter(Boolean).join(" · ");
}

/** Where a paused run stopped, why, and when it goes on: "Paused at extraction: 7 of 11 files attempted. NVIDIA could not
 *  answer (…). Continues by itself at 14:20, or when you switch the model. Nothing finished is read again." */
export function pausedSentence(pause: Pause): string {
  const files = pause.per_file && pause.total ? `: ${pause.done} of ${pause.total} files attempted` : "";
  if (pause.reason === "budget_cap") {
    return `Paused: ${lowerFirst(pause.said)} Stopped at ${pause.where}${files}. It goes on when the limit is raised or the agent ` +
      "is switched to a free model. Nothing finished is read again.";
  }
  if (pause.reason === "interrupted") {
    return `Paused at ${pause.where}${files}. ${pause.said} It goes on by itself now. Nothing finished is read again.`;
  }
  const question = pause.stage === "question" ? " Or write the question below: the run goes on with it." : "";
  const next = pause.resume_at ? `Continues by itself at ${clock(pause.resume_at)}, or when you switch the model.${question}`
    : pause.reason === "no_model" ? `${setupWaitsFor(pause.kind)}${question}`
      : `It tried again three times by itself: a person must resume it.${question}`;
  return `Paused at ${pause.where}${files}. ${pause.said} ${next} Nothing finished is read again.`;
}

/** How long a run has gone on, in minutes: "under a minute so far", "12 min so far" (slice 5c). */
export function soFar(startedAt: string | null, now: number = Date.now()): string {
  if (!startedAt) return "";
  const minutes = Math.floor((now - new Date(startedAt).getTime()) / 60_000);
  return minutes < 1 ? "under a minute so far" : `${minutes} min so far`;
}

/** The files a run reads: the read stage's count, else the room's files (slice 5c). */
function readingCount(run: Run, files: number): number {
  const read = run.stages.find((s) => s.id === "read");
  return read && read.total > 0 ? read.total : files;
}

export function Progress({ run, onResume, busy = false, files = 0 }: { run: Run; onResume?: () => void; busy?: boolean; files?: number }) {
  const [open, setOpen] = useState(run.state !== "done");
  if (run.state === "idle") return null;
  const running = run.state === "running";
  const pause = run.state === "paused" ? run.pause : null;
  const n = readingCount(run, files);
  const head = running ? (n ? `Reading ${n} ${n === 1 ? "file" : "files"}` : "Reading the delivery…")
    : run.state === "failed" ? "The run stopped" : pause ? "The run is paused" : "Last run";
  return (
    <section className={`dr-progress ${run.state}`} aria-live="polite" data-testid="run-progress" data-state={run.state}>
      <header className="spread">
        <span className="dr-progress-head">
          <strong>{head}</strong>
          {run.state === "done" && <span className="muted dr-small" data-testid="run-summary">{summary(run)}</span>}
          {running && <span className="muted dr-small" data-testid="run-elapsed">{soFar(run.started_at)}</span>}
        </span>
        {!running && <button type="button" className="dr-link" aria-expanded={open} onClick={() => setOpen(!open)} data-testid="run-steps-toggle">
          {open ? "Hide the steps" : "Show the steps"}</button>}
      </header>
      {running && (
        <p className="muted dr-small m-0" data-testid="run-reading-note">Sections fill in as the files are read. You can leave this page:
          the run goes on, and pauses if a model is busy.</p>
      )}
      {run.error && <p className="dr-bad" role="alert">{run.error}</p>}
      {pause && (
        <div className="dr-paused" data-testid="dr-run-paused" data-reason={pause.reason}>
          <p>{pausedSentence(pause)}</p>
          {pause.detail && <p className="muted dr-small dr-paused-detail">{pause.detail}</p>}
          {onResume && (
            <button type="button" className="btn" disabled={busy} onClick={onResume} data-testid="dr-run-resume">Resume now</button>
          )}
        </div>
      )}
      {(open || running) && (
        <ol className="dr-stages">
          {run.stages.map((s) => (
            <li key={s.id} className={s.state} data-testid={`stage-${s.id}`} data-state={s.state}>
              <span className="dr-stage-mark" aria-hidden>{MARK[s.state]}</span>
              <span className="dr-stage-label">{s.label}</span>
              <span className="sr-only">{STATE[s.state]}</span>
              {s.total > 0 && (s.state === "running" || s.state === "paused") && <span className="dr-stage-count tnum">{s.done} of {s.total}</span>}
              {s.note && <span className="dr-stage-note" data-testid={`stage-${s.id}-note`}>{s.state === "running" ? baseName(s.note) : s.note}</span>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function Intake({ projectId, run, files, uploads }: { projectId: string; run: Run | null; files: number; uploads: number }) {
  const client = useQueryClient();
  const { run: act, busy } = useMutation();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [ask, setAsk] = useState<Ask | null>(null);
  const params = { project_id: projectId };
  const running = run?.state === "running";

  const add = async (list: FileList | File[]) => {
    const chosen = Array.from(list);
    if (!chosen.length) return;
    const form = new FormData();
    for (const f of chosen) form.append("files", f, f.name);
    const got = await act(() => upload(UPLOADS, params, form), { reads: [UPLOADS] });
    setNote(got.problem ? { ok: false, text: got.problem }
      : { ok: true, text: `${chosen.length} ${chosen.length === 1 ? "file" : "files"} added${got.data && got.data.added.length < chosen.length ? " (some were already here)" : ""}. Run reads them.` });
  };
  const start = async () => {
    setAsk(null);
    const got = await act(() => send("post", RUN, params, {}), { write: (data, c) => put(c, [RUN, params, {}], data) });
    if (got.problem) setNote({ ok: false, text: got.problem }); else setNote(null);
    void readAgain(client, [RUN]);
  };
  // a run whose agents start on a paid model says what it should cost first, and starts only on the person's word; when
  // the estimate cannot be read, whether the run is paid is not known either, so it asks with the cost unknown (R07;
  // it once started without asking). The paid models' hard cap holds either way.
  const begin = async () => {
    let estimate: Estimate | null = null;
    let why: string | null = null;
    try {
      estimate = await fetchResource(client, ESTIMATE, params);
    } catch (e) {
      why = e instanceof Error ? e.message : null;
    }
    const failed = estimate === null;
    if (!failed && !estimate!.paid) { await start(); return; }
    setAsk(estimateGate(estimate, failed) === "ask-known" ? { gate: "ask-known", estimate: estimate! } : { gate: "ask-unknown", why });
  };
  const resume = async () => {
    const got = await act(() => send("post", RESUME, params, {}), { write: (data, c) => put(c, [RUN, params, {}], data) });
    if (got.problem) setNote({ ok: false, text: got.problem }); else setNote(null);
    void readAgain(client, [RUN]);
  };
  const empty = uploads === 0;
  return (
    <div className={`dr-intake${empty ? " empty" : ""}`}>
      <div className={`dr-drop${over ? " over" : ""}`} role="button" tabIndex={0} data-testid="dataroom-drop"
           onClick={() => input.current?.click()} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.current?.click(); } }}
           onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
           onDrop={(e) => { e.preventDefault(); setOver(false); void add(e.dataTransfer.files); }}>
        <Icon name="upload" size={22} />
        <span className="dr-drop-text">
          <strong>{empty ? "Drop the client's delivery here" : "Add more files"}</strong>
          <span className="muted">{empty ? "A zip, or many files at once: PDFs, Word, PowerPoint, spreadsheets, text and SAS exports, scans (read by OCR). Every file is read and kept." : `${uploads} ${uploads === 1 ? "upload" : "uploads"} so far · ${files} files read`}</span>
        </span>
        <input ref={input} type="file" multiple hidden data-testid="dataroom-upload" onChange={(e) => { if (e.target.files) void add(e.target.files); e.target.value = ""; }} />
      </div>
      <button type="button" className="btn primary dr-run" disabled={busy || running || empty || ask !== null} onClick={() => void begin()} data-testid="dataroom-run">
        {running ? "Running…" : files ? "Run again" : "Run"}
      </button>
      {ask && (
        <div className="banner warn dr-intake-note dr-confirm" role="alertdialog" aria-label="A run on a paid model" data-testid="dr-run-estimate"
             data-gate={ask.gate}>
          {ask.gate === "ask-known" ? (
            <span>
              This run uses a paid model: about <strong className="tnum">{dollars(ask.estimate.usd)}</strong> ({dollars(ask.estimate.usd_low)} to{" "}
              {dollars(ask.estimate.usd_high)} for {ask.estimate.files} {ask.estimate.files === 1 ? "file" : "files"} still to read). It pauses at the{" "}
              {dollars(ask.estimate.run_cap_usd)} limit for paid models. Start?
            </span>
          ) : (
            <span>
              The cost could not be estimated: start anyway? A run on a paid model still pauses at the limit for paid models.
              {ask.why ? <span className="muted" data-testid="dr-run-estimate-why"> The estimate&apos;s read said: {ask.why}.</span> : null}
            </span>
          )}
          <span className="dr-confirm-acts">
            <button type="button" className="btn primary" disabled={busy} onClick={() => void start()} data-testid="dr-run-confirm">Start</button>
            <button type="button" className="btn" onClick={() => setAsk(null)} data-testid="dr-run-cancel">Not now</button>
          </span>
        </div>
      )}
      {note && <div className={`banner ${note.ok ? "ok" : "err"} dr-intake-note`} role={note.ok ? "status" : "alert"} data-testid="intake-note">{note.text}</div>}
      {run && <Progress run={run} onResume={() => void resume()} busy={busy} files={files} />}
    </div>
  );
}
