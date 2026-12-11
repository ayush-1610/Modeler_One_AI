"use client";

import { useId, useState } from "react";

import { FeedbackDiagnosisView } from "@/components/campaign/Feedback";
import { Dialog } from "@/components/kit/Dialog";
import { useMutation, useResource, type After } from "@/lib/hooks";
import { evidenceOf } from "@/lib/run-plan";
import type { Escalation } from "@/lib/types";
import { resolveEscalation } from "@/lib/writes";
import { toast } from "@/components/kit/Toast";

type Result = { kind: "ok" | "err"; message: string } | null;

/** What a decision on an escalated stage changes: the open escalations, the campaigns and the monitor drawn on the
 *  server (the step bar's Run with it). */
const DECIDED: After = { reads: ["/api/v1/escalations", "/api/v1/campaigns", "/api/v1/campaigns/{campaign_id}"], server: true };

/** A stage's stop reason in words ("NO_PERMITTED_ACTION" → "no permitted action"); the code stays beside it. */
const said = (code: string) => code.replace(/_/g, " ").toLowerCase();

export function EscalationDecision({ escalation }: { escalation: Escalation }) {
  const { run, busy } = useMutation();
  const ids = useId();
  const [choice, setChoice] = useState<string>("");
  const [rationale, setRationale] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [result, setResult] = useState<Result>(null);
  const fb = escalation.feedback;
  // learn: the failing studies whose class may learn are preselected; new evidence: one measured value
  const [studies, setStudies] = useState<string[]>(
    () => fb?.failing.filter((f) => fb.classes[f.class]?.learn.possible).map((f) => f.study_id) ?? []);
  const [beyondCap, setBeyondCap] = useState("");
  const [evidence, setEvidence] = useState({ parameter: "", value: "", unit: "", reference: "" });
  // what the verdict being decided rests on (T92): a person signs on a fixture's, an unrecorded engine's or TEST ONLY
  // numbers only knowing it; a campaign whose record cannot be read says so
  const campaign = useResource("/api/v1/campaigns/{campaign_id}", { campaign_id: escalation.campaignId });
  const notEvidence = campaign.data ? evidenceOf(campaign.data).label : null;

  const option = escalation.options.find((o) => o.id === choice);
  const needsDeviation = choice === "learn" && fb
    ? studies.some((sid) => fb.classes[fb.failing.find((f) => f.study_id === sid)?.class ?? ""]?.learn.needs_deviation)
    : false;
  const evidenceValue = Number(evidence.value.replace(",", "."));
  const incomplete = choice === "learn" ? studies.length === 0 || (needsDeviation && !beyondCap.trim())
    : choice === "new_evidence" ? !evidence.parameter.trim() || !evidence.reference.trim() || !evidence.value.trim()
      || !Number.isFinite(evidenceValue)
    : false;

  async function submit() {
    setResult(null);
    // a signed decision, then the open escalations and the monitor (server-rendered) read again
    const { data, problem } = await run(() => resolveEscalation(escalation.campaignId, escalation.stage, {
        action: choice as "retry" | "accept_best" | "abort" | "approve" | "learn" | "new_evidence",
        note: rationale,
        ...(choice === "learn" ? { studies, beyond_cap: beyondCap } : {}),
        ...(choice === "new_evidence" ? { evidence: { parameter: evidence.parameter.trim(), value: evidenceValue,
          unit: evidence.unit.trim() || null, reference: evidence.reference.trim() } } : {}),
    }), DECIDED);
    setConfirming(false);
    if (!data) {
      setResult({ kind: "err", message: problem ?? "The decision was rejected." });
      return;
    }
    const message = `Decision recorded — the campaign is now ${data.status ?? "updated"}.` +
      (data.signature ? ` Signed: ${data.signature.manifestation}` : "");
    setResult({ kind: "ok", message });
    toast(`Decision recorded — the campaign is now ${data.status ?? "updated"}.`);
  }

  return (
    <div className="decision-form">
      {notEvidence ? (
        <p className="banner err mb-8" data-testid="decision-evidence-label">
          Not PBPK evidence: this campaign&apos;s numbers are not a real PK-Sim result on real data ({notEvidence}).
        </p>
      ) : campaign.problem ? (
        <p className="banner warn mb-8" data-testid="decision-evidence-label">
          What this campaign ran on is not known: its record could not be read ({campaign.problem}). Treat its numbers as
          unverified.
        </p>
      ) : !campaign.data && (
        <p className="muted mb-8" data-testid="decision-evidence-reading">Reading what this campaign&apos;s numbers rest on…</p>
      )}
      {/* what stopped, as the campaign recorded it (the console redesign's slice 6) */}
      <dl className="kv-list decision-facts" data-testid="decision-facts">
        <dt>Stage</dt><dd>{escalation.stage}</dd>
        <dt>Why it stopped</dt><dd>{said(escalation.reasonCode)} <code className="muted">{escalation.reasonCode}</code></dd>
        <dt>Evidence</dt><dd>{escalation.evidence}</dd>
      </dl>
      {fb && <FeedbackDiagnosisView diagnosis={fb} />}

      <div className="field">
        <label htmlFor={`${ids}-decision`}>Decision</label>
        <select id={`${ids}-decision`} value={choice} onChange={(e) => setChoice(e.target.value)} data-testid="decision-select">
          <option value="">Select an option…</option>
          {escalation.options.map((o) => (
            <option key={o.id} value={o.id} disabled={!!o.disabled}>{o.label}{o.disabled ? " — not possible" : ""}</option>
          ))}
        </select>
        {escalation.options.filter((o) => o.disabled).map((o) => (
          <p key={o.id} className="muted fs-12 m-4-0-0">{o.label.split(":")[0]}: {o.disabled}</p>
        ))}
      </div>

      {choice === "learn" && fb && (
        <div className="field" data-testid="learn-form">
          <label>Studies to move to the internal set (a MAP deviation, signed with this decision)</label>
          {fb.failing.map((f) => {
            const cls = fb.classes[f.class];
            return (
              <label key={f.study_id} className="row gap-6 fw-400">
                <input type="checkbox" disabled={!cls?.learn.possible} checked={studies.includes(f.study_id)}
                  onChange={(e) => setStudies((cur) => e.target.checked ? [...cur, f.study_id] : cur.filter((x) => x !== f.study_id))} />
                <code>{f.study_id}</code> trains {f.learn_stage}; then S5 judges {cls?.unspent.join(", ") || "nothing"}
              </label>
            );
          })}
          {needsDeviation && (
            <textarea rows={2} value={beyondCap} onChange={(e) => setBeyondCap(e.target.value)} data-testid="beyond-cap"
              placeholder="This class already had its learn cycle. Why another one is justified — recorded as a deviation." />
          )}
        </div>
      )}

      {choice === "new_evidence" && (
        <div className="field" data-testid="evidence-form">
          <label>The measured value (in the CPF&apos;s own unit; it replaces the parameter and is not fitted again)</label>
          <div className="row gap-6 flex-wrap">
            <input placeholder="CPF parameter id, e.g. phys.solubility.ref" value={evidence.parameter}
              onChange={(e) => setEvidence({ ...evidence, parameter: e.target.value })} data-testid="evidence-parameter" />
            <input placeholder="value" inputMode="decimal" value={evidence.value} className="w-100"
              onChange={(e) => setEvidence({ ...evidence, value: e.target.value })} data-testid="evidence-value" />
            <input placeholder="unit" value={evidence.unit} className="w-100"
              onChange={(e) => setEvidence({ ...evidence, unit: e.target.value })} data-testid="evidence-unit" />
          </div>
          <input placeholder="Source: the report or publication it was measured in" value={evidence.reference}
            onChange={(e) => setEvidence({ ...evidence, reference: e.target.value })} data-testid="evidence-reference" className="mt-6" />
          <p className="muted fs-12 m-4-0-0">
            The whole chain re-runs from the new CPF and S5 re-judges the same studies; the report says the change was
            prompted by S5, and the verdict needs a model-risk review.
          </p>
        </div>
      )}

      <div className="field">
        <label htmlFor={`${ids}-rationale`}>Rationale</label>
        <textarea id={`${ids}-rationale`} rows={2} value={rationale} onChange={(e) => setRationale(e.target.value)}
          placeholder="Recorded with the decision in the audit trail." />
      </div>

      <div className="row decision-submit">
        <button className="btn primary" disabled={!choice || busy || incomplete || (!campaign.data && !campaign.problem)}
                onClick={() => setConfirming(true)}
          data-testid="decision-sign">
          Sign &amp; submit
        </button>
        <span className="muted fs-13">Every decision is an approval and is signed (Part 11).</span>
      </div>

      {result && (
        <div className={`banner ${result.kind === "ok" ? "ok" : "err"} mt-12`} role={result.kind === "ok" ? "status" : "alert"}
             data-testid="decision-result">
          {result.message}
        </div>
      )}

      {confirming && (
        <Dialog title="Electronic signature" size="narrow" testId="decision-confirm-dialog"
                onClose={() => { if (!busy) setConfirming(false); }}>
          <>
            <p className="muted">
              You are about to sign the decision <strong>{option?.label}</strong> for stage {escalation.stage} of
              campaign {escalation.campaignId}. This is recorded as an <em>Approved</em> signature bound to the
              decision; your password is never entered into Modeler One — the signature is taken from your
              session&apos;s step-up authentication.
            </p>
            <div className="dialog-actions">
              <button className="btn" disabled={busy} onClick={() => setConfirming(false)}>Cancel</button>
              <button className="btn primary" disabled={busy} onClick={() => void submit()} data-testid="decision-confirm">
                {busy ? "Submitting…" : "Sign & submit"}
              </button>
            </div>
          </>
        </Dialog>
      )}
    </div>
  );
}
