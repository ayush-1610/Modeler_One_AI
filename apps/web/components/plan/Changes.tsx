"use client";

// "Changes since signing", the MAP's last tab (T92 screen 2; inventory (c)): why the MAP is out of date, the deviations
// (D-14) pending and signed with who, when, against which MAP and into which (the API's `deviations`, never recounted),
// the plan versions saved since the signed MAP was generated with their changes (`GET /artifacts/model_plan/main/history`
// `changes[]`), then the live validator (MS-01) and the changes from the MS-01 default, moved here from "Validator and
// changes". Read-only members read all of it; the controls are the plan owner's. No value is drawn here that the plan
// does not hold: the plan carries study ids, roles, fits and reasons, and after the signature D-15 blinding is lifted.

import { useState } from "react";

import { Button } from "@/components/kit/Button";
import { useReadOnly } from "@/components/plan/ReadOnly";
import { useResource } from "@/lib/hooks";
import { nothingToSign, signedPlanVersion, type DiffRow, type PlanView } from "@/lib/plan";
import { whenText } from "@/lib/words";

type Decide = (id: string, accept: boolean, reason: string) => Promise<string | null>;
type Acknowledge = (id: string, reason: string) => Promise<string | null>;

/** A changed value as a line can hold it: short JSON, cut at 80 characters. */
function shown(value: unknown): string {
  if (value === undefined || value === null) return "—";
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return text.length > 80 ? `${text.slice(0, 79)}…` : text;
}

function DiffView({ rows, onDecide }: { rows: DiffRow[]; onDecide: Decide }) {
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const readOnly = useReadOnly();
  if (!rows.length) return <p className="muted m-0" data-testid="diff-empty">The plan is the MS-01 default: no departure.</p>;
  return (
    <>
      <div className="tbl-scroll"><table data-testid="diff">
        <thead><tr><th>Change</th><th>MS-01 default</th><th>Plan</th><th>By · why</th><th /></tr></thead>
        <tbody>
          {rows.map((d, i) => (
            <tr key={`${d.kind}-${d.target}-${i}`} className={d.status === "PENDING" ? "pending" : ""} data-testid={`diff-${d.target}`}>
              <td><span className="chip neutral">{d.kind}</span> <code>{d.target}</code></td>
              <td className="diff-from">{String(d.from)}</td>
              <td className="diff-to">{String(d.to)}</td>
              <td className="fs-13">{d.by}{d.status === "PENDING" ? " (proposed)" : ""}<div className="muted">{d.reason}</div></td>
              <td>
                {d.status === "PENDING" && d.proposal && readOnly ? <span className="chip medium">proposed</span>
                  : d.status === "PENDING" && d.proposal ? (
                  <div className="row gap-4">
                    <input placeholder="why" aria-label={`why decide ${d.target}`} value={reasons[d.proposal] ?? ""} className="w-120"
                           onChange={(e) => setReasons({ ...reasons, [d.proposal as string]: e.target.value })} />
                    <Button className="btn tiny" disabled={!reasons[d.proposal]?.trim()} why="Type why first"
                            onClick={async () => setError(await onDecide(d.proposal as string, true, reasons[d.proposal as string]))}>Accept</Button>
                    <Button className="btn tiny" disabled={!reasons[d.proposal]?.trim()} why="Type why first"
                            onClick={async () => setError(await onDecide(d.proposal as string, false, reasons[d.proposal as string]))}>Reject</Button>
                  </div>
                ) : <span className="chip low">applied</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table></div>
      {error && <div className="banner err">{error}</div>}
    </>
  );
}

function ValidatorPanel({ view, onAcknowledge }: { view: PlanView; onAcknowledge: Acknowledge }) {
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const readOnly = useReadOnly();
  const open = view.violations.filter((v) => v.severity === "error" || !v.acknowledged);
  const done = view.violations.filter((v) => v.severity === "warning" && v.acknowledged);
  return (
    <div data-testid="validator">
      {open.length === 0 ? <div className="banner ok" data-testid="validator-green">Green: no open MS-01 rule violation.</div> : (
        <ul className="violations">
          {open.map((v) => (
            <li key={v.id} className={v.severity} data-testid={`violation-${v.id}`}>
              <span className={`chip ${v.severity === "error" ? "high" : "medium"}`}>{v.severity}</span> {v.message}
              {v.severity === "warning" && !readOnly && (
                <span className="row gap-4 mt-4">
                  <input placeholder="accept it because…" aria-label={`why accept ${v.id}`} value={reasons[v.id] ?? ""} className="flex-1"
                         onChange={(e) => setReasons({ ...reasons, [v.id]: e.target.value })} />
                  <Button className="btn tiny" disabled={!reasons[v.id]?.trim()} why="Type why you accept it first"
                          onClick={async () => setError(await onAcknowledge(v.id, reasons[v.id]))}>Acknowledge</Button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {done.length > 0 && <p className="muted fs-12">Acknowledged (they become MAP limitations): {done.map((v) => v.message).join(" · ")}</p>}
      {error && <div className="banner err">{error}</div>}
    </div>
  );
}

/** Why the MAP is out of date, in the API's words: the plan's own reasons (inputs or brief changed) and the signed MAP's
 *  (the plan changed after it was generated). */
function WhyOutOfDate({ view }: { view: PlanView }) {
  const plan = view.artifact.status === "STALE" ? view.artifact.stale_reasons : [];
  const map = view.map?.status === "STALE" ? view.map.stale_reasons : [];
  if (!view.signed) {
    return <p className="muted m-0" data-testid="changes-stale">No MAP is signed yet: the plan is compared with the MS-01 default
      below{plan.length ? <>; the plan itself is out of date: {plan.join("; ")}</> : ""}.</p>;
  }
  if (!plan.length && !map.length) return <p className="muted m-0" data-testid="changes-stale">Nothing: the signed MAP is current.</p>;
  return (
    <ul className="flags" data-testid="changes-stale">
      {plan.map((r) => <li key={`plan-${r}`}>The plan: {r}</li>)}
      {map.map((r) => <li key={`map-${r}`}>The signed MAP: {r}</li>)}
      {nothingToSign(view) && <li>No deviation waits: the change is not one the MAP records (the canvas layout), so there is
        nothing to sign and the signed MAP stands.</li>}
    </ul>
  );
}

function Deviations({ view }: { view: PlanView }) {
  const all = view.deviations ?? [];
  if (!all.length) return <p className="muted m-0" data-testid="changes-deviations">No deviation: nothing changed after a signature.</p>;
  return (
    <div className="tbl-scroll">
      <table data-testid="changes-deviations">
        <thead><tr><th>Change</th><th>Why</th><th>By · when</th><th>Against</th><th>Signature</th></tr></thead>
        <tbody>
          {all.map((d, i) => (
            <tr key={i} data-testid={`deviation-${i}`} className={d.signature_id ? "" : "pending"}>
              <td><span className="chip neutral">{d.kind}</span> <code>{d.target}</code> {d.change}</td>
              <td className="fs-13">{d.reason}</td>
              <td className="fs-13 nowrap">{d.by}<div className="muted">{whenText(d.at)}</div></td>
              <td className="nowrap">against MAP v{d.against_map}</td>
              <td className="nowrap">{d.signature_id
                ? <span className="chip low" title={`signature ${d.signature_id}`}>signed into MAP v{d.signed_map}</span>
                : <span className="chip medium">pending</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The plan versions saved after the one the signed MAP was generated from, each with what it changed. */
function VersionsSince({ projectId, view }: { projectId: string; view: PlanView }) {
  const since = signedPlanVersion(view);
  const history = useResource("/api/v1/projects/{project_id}/artifacts/{kind}/{artifact_id}/history",
                              { project_id: projectId, kind: "model_plan", artifact_id: "main" }, { enabled: since !== null });
  if (since === null) return <p className="muted m-0" data-testid="changes-versions">No MAP is signed yet.</p>;
  if (history.problem) return <div className="banner err" data-testid="changes-versions">The plan&apos;s versions could not be read: {history.problem}</div>;
  if (!history.data) return <p className="muted m-0" data-testid="changes-versions">Reading the plan&apos;s versions…</p>;
  const later = history.data.versions.filter((v) => v.version > since).sort((a, b) => a.version - b.version);
  if (!later.length) {
    return <p className="muted m-0" data-testid="changes-versions">None: the signed MAP was generated from plan v{since}, the latest.</p>;
  }
  return (
    <ol className="map-versions" data-testid="changes-versions">
      {later.map((v) => (
        <li key={v.version} data-testid={`plan-version-${v.version}`}>
          <strong>Plan v{v.version}</strong> <span className="muted">· {v.created_by} · {whenText(v.created_at)} · {v.reason}</span>
          {v.changes.length > 0 && (
            <ul className="plain fs-12">
              {v.changes.slice(0, 12).map((c, i) => (
                <li key={i}><span className="chip neutral">{c.kind}</span> <code>{c.path}</code>{" "}
                  {c.kind === "added" ? shown(c.after) : c.kind === "removed" ? shown(c.before) : <>{shown(c.before)} → {shown(c.after)}</>}</li>
              ))}
              {v.changes.length > 12 && <li className="muted">and {v.changes.length - 12} more (History, Versions)</li>}
            </ul>
          )}
        </li>
      ))}
    </ol>
  );
}

export function ChangesSinceSigning({ projectId, view, onAcknowledge, onDecide }: {
  projectId: string; view: PlanView; onAcknowledge: Acknowledge; onDecide: Decide;
}) {
  return (
    <div id="review-validator">
      <section className="panel" aria-labelledby="changes-since-title">
        <div className="panel-head"><h2 id="changes-since-title">Changes since signing</h2></div>
        <div className="panel-body">
          <h3 className="mt-0">Why the MAP is out of date</h3>
          <WhyOutOfDate view={view} />
          <h3>Deviations (ICH M15)</h3>
          <Deviations view={view} />
          <h3>Plan versions since the signature</h3>
          <VersionsSince projectId={projectId} view={view} />
        </div>
      </section>
      <div className="cols-2">
        <section className="panel" aria-labelledby="validator-title">
          <div className="panel-head"><h2 id="validator-title">Live validator (MS-01)</h2></div>
          <div className="panel-body"><ValidatorPanel view={view} onAcknowledge={onAcknowledge} /></div>
        </section>
        <section className="panel" aria-labelledby="changes-title">
          <div className="panel-head"><h2 id="changes-title">Changes from the MS-01 default</h2></div>
          <div className="panel-body">
            <DiffView rows={view.diff} onDecide={onDecide} />
            {view.plan.default_rationale.length > 0 && (
              <details className="mt-8"><summary className="muted">MS-01 split rationale and limitations</summary>
                <ul className="flags">{[...view.plan.default_rationale, ...view.plan.default_limitations].map((r) => <li key={r}>{r}</li>)}</ul>
              </details>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
