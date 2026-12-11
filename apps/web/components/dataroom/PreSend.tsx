"use client";

// The pre-send parts of Inputs that live in the room (T18c; parity v2 I8 and I12a): the simulation settings (what
// PK-Sim's calculation settings and solver are for each study, and a `sim.*` value a person adds) and the status strip
// (where the project stands, step by step, and what each waits on). Inputs stays the record page after the send (option b);
// both read and write through the same API calls as Inputs (no second write path).

import Link from "next/link";
import { useState } from "react";

import { InputRows, type Row } from "@/components/inputs/InputRows";
import type { Run } from "@/components/inputs/InputsTodo";
import { useMayWrite } from "@/components/start/may-write";
import { narrow, send, type Envelope, type Schema } from "@/lib/api";
import { when, type Publication } from "@/lib/dataroom";
import { useMutation, useResource, type After } from "@/lib/hooks";
import { STEP_ROUTES } from "@/lib/pipeline";
import { plain } from "@/lib/plain";
import { STEP_NAME } from "@/lib/portfolio";
import { stepReason } from "@/lib/words";

import { PUBLICATION } from "./acts";
import { Card, Nothing } from "./kit";

const INPUTS = "/api/v1/projects/{project_id}/inputs" as const;
const STEPS = "/api/v1/projects/{project_id}/steps" as const;
const CLIENT_DATA = "/api/v1/projects/{project_id}/client-data" as const;

type Study = Schema<"InputStudyRow">;
type View = { compound: Row[]; studies: Study[]; todo: Record<string, unknown>[] };

/** I8: the settings and the solver per study, and the form that adds a `sim.*` value. */
export function SimSettings({ projectId }: { projectId: string }) {
  const page = useResource(INPUTS, { project_id: projectId }, { select: (d) => narrow<View>(d) });
  const mutation = useMutation();
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const write = useMayWrite();
  const view = page.data;
  if (page.problem) return <div className="banner err" role="alert">{page.problem}</div>;
  if (!view) return <Nothing>Reading the settings…</Nothing>;
  const run: Run = async <T,>(fn: () => Promise<Envelope<T>>, ok: string, after: After<T>) => {
    const { problem } = await mutation.run(fn, after);
    setNotice(problem ? { ok: false, text: problem } : ok ? { ok: true, text: ok } : null);
    return problem;
  };
  const rows = view.compound.filter((r) => r.tab === "settings");
  const todo = (view.todo as { tab?: string; kind?: string; target: string }[]).filter((i) => i.tab === "settings" && i.kind !== "confirm");
  const used = view.studies.filter((s) => !s.excluded);
  return (
    <div data-testid="sim-settings">
      <Card title="Simulation settings" testId="sim-settings-card">
        <p className="m-0">PK-Sim&apos;s default calculation methods and solver settings are used. Each study runs over its full sampling time.
          Dosing for predictions is set on the MAP.</p>
        {/* read only (T92): the settings as they stand; Inputs' rows draw their own controls, so they are held disabled */}
        <fieldset disabled={!write} style={{ display: "contents" }}>
          <InputRows rows={rows} todo={todo as never} projectId={projectId} run={run}
                     emptyTitle="Nothing to set" empty="PK-Sim's default calculation methods are used: nothing to set." />
        </fieldset>
        {notice && <div className={`banner ${notice.ok ? "ok" : "err"}`} role={notice.ok ? "status" : "alert"}>{notice.text}</div>}
      </Card>
      <Card title="Solver settings, per study" testId="sim-solver">
        {used.length === 0 ? <Nothing>No study yet.</Nothing> : (
          <table>
            <tbody>
              {used.map((s) => {
                const solver = ((s.facts as Record<string, unknown>).solver ?? {}) as Record<string, number>;
                return (
                  <tr key={s.study_id} data-testid={`solver-${s.study_id}`}>
                    <td><strong>{s.study_id}</strong></td>
                    <td>{Object.keys(solver).length ? Object.entries(solver).map(([k, v]) => `${k} ${v}`).join(" · ")
                      : <span className="muted">PK-Sim&apos;s defaults</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

/** Decision D1 (T92): the "Sent to PK-Sim" record is shown when Inputs is reachable today: Start is done, Inputs holds a
 *  value or a study, a client file was given to Inputs, or a send was made. While the reads answer it counts as no (the
 *  record appears when they answer). */
export function useSentReachable(projectId: string, last: Publication["last"]): boolean {
  const params = { project_id: projectId };
  const steps = useResource(STEPS, params, { select: (d) => d.steps });
  const held = useResource(INPUTS, params, { select: (d) => d.records.length + d.studies.length });
  const files = useResource(CLIENT_DATA, params, { select: (d) => d.files.length });
  const startDone = steps.data?.find((s) => s.step === "start")?.state === "done";
  return Boolean(last) || startDone || (held.data ?? 0) > 0 || (files.data ?? 0) > 0;
}

// the step's own sentence when the readiness check is out of date (`steps.inputs_step`): the check runs again here (N-08)
const STALE = /changed since they were last checked/i;

/** "Check them again" (UX chat N-08): the readiness check run again, with the same call Inputs makes when it opens
 *  (`POST /inputs:assemble`); the steps and the slot map read again after it. Drawn disabled where the person may not
 *  change the project. */
function CheckAgain({ projectId }: { projectId: string }) {
  const { run, busy } = useMutation();
  const [problem, setProblem] = useState<string | null>(null);
  const write = useMayWrite();
  const after: After = { reads: [STEPS, INPUTS, "/api/v1/projects/{project_id}/slots", PUBLICATION], server: true };
  return (
    <>
      {" "}<button type="button" className="btn small" disabled={!write || busy} data-testid="status-check-again"
                   onClick={async () => setProblem((await run(() => send("post", "/api/v1/projects/{project_id}/inputs:assemble",
                                                                         { project_id: projectId }, {}), after)).problem)}>
        {busy ? "Checking…" : "Check them again"}</button>
      {problem && <span className="dr-small" role="alert"> {problem}</span>}
    </>
  );
}

const STATE_WORD: Record<Schema<"StepRow">["state"], string> = {
  done: "done", needs_you: "waits on you", running: "running", not_started: "not started",
};
/** I12a: the status strip, one chip per step with what it waits on. Start is the room's question section. Each step has
 *  the side navigation's name (UX-03, ST-39: "Data", not "Inputs"); a reason is said in words, without the check's
 *  reference (§5: "every required slot filled (slot-first decision 3)"). T92 adds, without taking anything away (the
 *  owner's hold on DR-16): a stale check's reason gets "Check them again" (N-08), and before a send one line says the data
 *  is not sent to PK-Sim yet, what still keeps it, and the way to the send. */
export function StatusStrip({ projectId, go }: { projectId: string; go: (section: string) => void }) {
  const steps = useResource(STEPS, { project_id: projectId }, { select: (d) => d.steps });
  const plan = useResource(PUBLICATION, { project_id: projectId });
  const rows = steps.data;
  if (!rows) return null;
  const waiting = rows.find((s) => s.state === "needs_you");
  const p = plan.data;
  return (
    <div className="dr-status-strip" data-testid="room-status-strip" role="status">
      <ol className="dr-status-steps row" style={{ listStyle: "none", padding: 0, margin: "0 0 4px", gap: 20, flexWrap: "wrap" }}>
        {rows.map((s) => (
          <li key={s.step} data-testid={`status-step-${s.step}`} data-state={s.state}>
            <Link href={s.step === "start" ? STEP_ROUTES.start(projectId) : STEP_ROUTES[s.step](projectId)} prefetch={false}>{STEP_NAME[s.step]}</Link>
            {" "}<span className="muted">{STATE_WORD[s.state]}</span>
          </li>
        ))}
      </ol>
      {waiting && waiting.reasons.length > 0 && (
        <p className="m-0 dr-small" data-testid="status-waiting"><strong>{STEP_NAME[waiting.step]} waits on you:</strong>{" "}
          {waiting.reasons.map((r) => plain(stepReason(r, waiting.formulation))).join(" · ")}
          {waiting.reasons.some((r) => STALE.test(r)) && <CheckAgain projectId={projectId} />}</p>
      )}
      {p && !p.last && (
        <p className="m-0 dr-small" data-testid="status-send">
          <strong>Not sent to PK-Sim yet</strong>
          {p.blocked.length > 0 ? `: ${p.blocked.length} ${p.blocked.length === 1 ? "thing keeps" : "things keep"} it from being sent.`
            : ": nothing keeps it from being sent."}{" "}
          <a href="?section=scenarios" onClick={(e) => { e.preventDefault(); go("scenarios"); }} data-testid="status-send-open">Open the send</a>
        </p>
      )}
    </div>
  );
}

/** Decision D2 (T92): after a send, one line on every section before it: what was sent stays as sent until the person
 *  sends again, and the way to the send. */
export function SentLine({ last, go }: { last: NonNullable<Publication["last"]>; go: (section: string) => void }) {
  return (
    <p className="banner info dr-sent-line" role="status" data-testid="sent-line">
      <span>Sent to PK-Sim by <strong>{last.by}</strong> at {when(last.at)}: a change here reaches PK-Sim when you send again.</span>{" "}
      <a href="?section=scenarios" onClick={(e) => { e.preventDefault(); go("scenarios"); }} data-testid="sent-line-send">Open the send</a>
    </p>
  );
}
