"use client";

import { useState } from "react";

import { Banner } from "@/components/kit";
import { ReadOnlyControls } from "@/components/kit/ReadOnlyNotice";
import { useResource } from "@/lib/hooks";
import { mapRecord, maySignMap, planFacts, startBody, type Prepared } from "@/lib/run-plan";
import { prepareCampaign, signMap, startCampaign } from "@/lib/writes";

/**
 * The Run page's campaign start for the uploaded studies, in two steps (T64, the owner 2026-12-10): prepare the Model
 * Analysis Plan from the stored CPF and studies and show what it holds; then a MIDD lead (the reviewer role, which the
 * API requires for a MAP's approval) signs it (Part 11, step-up) and the campaign starts with everything prepare
 * staged, the model system included, and the live monitor opens. Nobody signs a plan this page has not shown.
 */
export function RunCampaignButton({
  projectId,
  questionId,
  compound,
  stages,
  held = null,
  openAt = "/campaigns/",
}: {
  projectId: string;
  questionId: string;
  compound: string;
  /** Omit to run every MS-01 stage (the default): a stage without data is skipped with its reason. */
  stages?: string[];
  /** Why nothing starts now (a campaign of the project is under way), said beside the held button; null when it may. */
  held?: string | null;
  /** Where the started campaign opens, its id appended: its own page (the default), or the Run screen's
   *  `/projects/{id}/run?campaign=` (T92), so a start from there stays on the Run screen. */
  openAt?: string;
}) {
  const me = useResource("/api/v1/me", {}, { select: (d) => d.roles });
  const [prepared, setPrepared] = useState<Prepared | null>(null);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState("");
  const [error, setError] = useState<string | null>(null);
  // the MAP hash already signed here: a retry after a failed start starts again without a second signature
  const [signedSha, setSignedSha] = useState<string | null>(null);

  async function prepare() {
    setBusy(true);
    setError(null);
    setStep("Preparing the plan…");
    try {
      const prep = await prepareCampaign(projectId, questionId, { compound, stages });
      if (prep.errors?.length || !prep.data) setError(prep.errors?.[0]?.message ?? "The plan could not be prepared.");
      else setPrepared(prep.data);
    } catch {
      setError("Could not reach the API while preparing the plan.");
    } finally {
      setBusy(false);
      setStep("");
    }
  }

  async function signAndRun(p: Prepared) {
    setBusy(true);
    setError(null);
    let doing = "signing the plan";
    try {
      if (signedSha !== p.map_sha256) {
        setStep("Signing the plan…");
        const signed = await signMap(projectId, mapRecord(projectId, p));
        if (!signed.ok) {
          setError(`The plan was not signed: ${signed.error ?? "the identity check was not completed"}`);
          return;
        }
        setSignedSha(p.map_sha256);
      }
      doing = "starting the campaign";
      setStep("Starting the campaign on the engine…");
      const started = await startCampaign(projectId, startBody(p));
      if (started.campaign_id) window.location.assign(`${openAt}${started.campaign_id}`);
      else setError(`The plan is signed; the campaign did not start: ${started.error ?? "no campaign id returned"}`);
    } catch {
      setError(`Could not reach the API while ${doing}.`);
    } finally {
      setBusy(false);
      setStep("");
    }
  }

  const facts = prepared ? planFacts(prepared) : null;
  const signer = maySignMap(me.data, Boolean(me.problem));
  const again = () => { setPrepared(null); setError(null); };
  return (
    <div data-testid="run-plan">
      {!prepared && (
        <div className="row items-center gap-10">
          {/* preparing is the project owner's (UX-09); signing the plan it shows is a reviewer's, never held here */}
          <ReadOnlyControls projectId={projectId}>
            <button className="btn primary" disabled={busy || held !== null} onClick={prepare}>{busy ? "Preparing…" : "Prepare the plan"}</button>
          </ReadOnlyControls>
          {held && <span className="muted" data-testid="run-plan-held">{held}</span>}
          {step && <span className="muted">{step}</span>}
        </div>
      )}
      {prepared && facts && (
        <div data-testid="run-plan-facts">
          <p className="mt-0">
            Model analysis plan <code>{prepared.map_id}</code>, acceptance tier <strong>{prepared.tier}</strong>.
          </p>
          <div>
            <div className="muted">Studies it fits and checks</div>
            <ul className="mt-0">{facts.studies.map((s) => <li key={s}>{s}</li>)}</ul>
          </div>
          {facts.notEvaluable.length > 0 && (
            <div data-testid="run-plan-not-evaluable">
              <div className="muted">Not evaluable (no observed profile)</div>
              <ul className="mt-0">{facts.notEvaluable.map((s) => <li key={s}>{s}</li>)}</ul>
            </div>
          )}
          {facts.notEvaluated.length > 0 && (
            <div>
              <div className="muted">Not evaluated by the model system</div>
              <ul className="mt-0">{facts.notEvaluated.map((s) => <li key={s}>{s}</li>)}</ul>
            </div>
          )}
          {facts.system && <p className="mt-0">The model system is included (<code>{facts.system}</code>).</p>}
          {facts.blockers.length > 0 && (
            <Banner tone="warn" testId="run-plan-blockers">
              Before it can be signed, the applications still need:
              <ul className="mb-0">{facts.blockers.map((b) => <li key={b}>{b}</li>)}</ul>
            </Banner>
          )}
          {signer ? (
            <div>
              <p className="muted mt-0">
                Meaning: approval of this plan. Your identity provider asks you to confirm it is you; the plan&apos;s hash is
                recorded with your name and the time.
              </p>
              <div className="row items-center gap-10">
                <button className="btn primary" disabled={busy || held !== null || facts.blockers.length > 0} onClick={() => signAndRun(prepared)}>
                  {busy ? "Working…" : signedSha === prepared.map_sha256 ? "Start the campaign again" : "Sign the plan and run"}
                </button>
                <button className="btn" disabled={busy} onClick={again}>Prepare again</button>
                {step && <span className="muted">{step}</span>}
              </div>
            </div>
          ) : (
            <div className="row items-center gap-10" data-testid="run-plan-needs-signer">
              <span className="muted">
                {me.data ? "A MIDD lead (the reviewer role) signs this plan; it is ready for one on this page."
                  : "Checking who may sign…"}
              </span>
              <button className="btn" disabled={busy} onClick={again}>Prepare again</button>
            </div>
          )}
        </div>
      )}
      {error && <div className="banner err mt-10" role="alert">{error}</div>}
    </div>
  );
}
