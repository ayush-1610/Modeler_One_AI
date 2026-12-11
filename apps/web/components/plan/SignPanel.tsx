"use client";

// The MAP's signature panel (T92 screen 2; moved out of the plan page, MAP-10 to MAP-22): where the MAP stands (draft,
// signed by whom and when, changed since signing: read from the API, so it stays after a reload), what blocks signing,
// what the MIDD lead signs and what the signature means, beside the button (21 CFR 11.50; the Run page's prepare path
// said it, this one did not, inventory (c) 4). "Approve and sign" is drawn for the MIDD lead only (`modeler-reviewer`:
// `plan:sign`'s `MiddLead`); every other member reads that it waits for the MIDD lead. The step-up comes from the token
// (`lib/api.ts` opens the step-up dialog on the API's 403 STEP_UP_*), never a password. After signing the campaign
// starts on Run (D4): the panel links there.

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/kit/Button";
import { toast } from "@/components/kit/Toast";
import { offered, type Abilities } from "@/lib/abilities";
import type { Envelope, Schema } from "@/lib/api";
import type { useMutation } from "@/lib/hooks";
import {
  PLAN_CHANGED, ROLE_LABEL, mapSigner, mapState, nothingToSign, pendingDeviations, planApi, signBlock, type PlanView, type Role,
} from "@/lib/plan";
import type { ReviewPage } from "@/lib/review";
import { screenHref } from "@/lib/screens";
import { agentName, readinessText, upperFirst, whenText } from "@/lib/words";

type Apply = <T>(call: () => Promise<Envelope<T>>, ok?: string) => Promise<string | null>;
type Run = ReturnType<typeof useMutation>["run"];

const ROLES: Role[] = ["S1", "S2", "S3", "S5", "S6", "SUPPORTIVE"];
const STATE_CHIP = { draft: "neutral", signed: "low", changed: "medium" } as const;
const hours = (seconds: number) => `${+(seconds / 3600).toFixed(2)} h`;

/** What the MIDD lead signs, from the plan the API sends and its review: the objective, the studies and their roles, the
 *  parameters estimated, the acceptance criteria (the ruleset's provisional marker kept), the budget, the limitations and
 *  the deviations waiting. Nothing here is computed in the browser beyond grouping and counting what the API listed. */
function WhatYouSign({ view, review }: { view: PlanView; review: ReviewPage | null }) {
  const structure = view.plan.structure;
  const pending = pendingDeviations(view);
  const byRole = ROLES.map((r) => [r, view.overall_data.studies.filter((s) => s.role === r).map((s) => s.study_id)] as const)
    .filter(([, ids]) => ids.length > 0);
  const estimated = review?.estimation.filter((r) => r.estimated) ?? [];
  const mayFit = review?.estimation.filter((r) => r.diagnosis_may_fit).length ?? 0;
  const groups = Object.entries(view.plan.fit_groups);
  const a = review?.acceptance;
  const reading = <span className="muted">reading…</span>;
  return (
    <dl className="map-sign-what" data-testid="map-what-you-sign" aria-label="What you are signing">
      <dt>Objective</dt>
      <dd data-testid="sign-objective">{structure.objective} · {structure.context_of_use}</dd>
      <dt>Studies and roles</dt>
      <dd data-testid="sign-studies">
        {byRole.length === 0 ? <span className="muted">no study</span> : byRole.map(([role, ids]) => (
          <div key={role}>{ROLE_LABEL[role]}: {ids.join(", ")}</div>
        ))}
      </dd>
      <dt>Parameters to estimate</dt>
      <dd data-testid="sign-estimate">
        {!review ? reading : <>
          {estimated.length === 0 && groups.length === 0 ? "none chosen by a person" : estimated.map((r) => (
            <div key={r.id}><code>{r.id}</code> in {r.estimated!.stages.join(", ")} [{r.estimated!.lower}, {r.estimated!.upper}] {r.estimated!.scale}</div>
          ))}
          {groups.map(([name, g]) => <div key={name}>{name}: {g.members.join(", ")} fitted as one</div>)}
          {mayFit > 0 && <div className="muted">the diagnosis may fit {mayFit} MS-01 candidate{mayFit === 1 ? "" : "s"} within MS-01&apos;s default bounds</div>}
        </>}
      </dd>
      <dt>Model risk and acceptance criteria</dt>
      <dd data-testid="sign-acceptance">
        {!a ? reading : !a.tier ? <span className="muted">no tier: the model risk is not set</span> : <>
          {a.tier} model risk: {[...a.pk_parameters, ...a.ddi_ratios].map((c) => `${c.quantity} ${c.max_fold !== null
            ? `within ${c.max_fold}-fold` : c.guest_delta !== null ? `Guest limits δ = ${c.guest_delta}` : "—"}`).join(", ")};
          at least {Math.round(Number(a.min_fraction_within) * 100)} % within.
          {a.internal_target_pe !== null && <> Internal target |PE| ≤ {a.internal_target_pe} %{a.target_default ? " (default, UNVERIFIED)" : ""}.</>}
          {" "}<span className="chip medium" title={`ruleset ${a.ruleset}`}>provisional (SME)</span>
          <span className="muted"> ruleset {a.ruleset}{a.status === "UNVERIFIED" ? ", UNVERIFIED until the SME signs" : ""}</span>
        </>}
      </dd>
      <dt>Budget</dt>
      <dd data-testid="sign-budget">{hours(structure.campaign_budget_seconds)}, split across the stages by MS-01&apos;s fixed shares
        {review ? ` (${review.stages.length} stages)` : ""}</dd>
      <dt>Limitations</dt>
      <dd data-testid="sign-limitations">
        {!review ? reading : review.limitations.length === 0 ? "none" : (
          <details><summary>{review.limitations.length} limitation{review.limitations.length === 1 ? "" : "s"} the MAP names</summary>
            <ul className="flags">{review.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
          </details>
        )}
      </dd>
      <dt>Deviations pending</dt>
      <dd data-testid="sign-deviations">
        {pending.length === 0 ? "none" : pending.map((d, i) => (
          <div key={i}><code>{d.target}</code> {d.change}: {d.reason} <span className="muted">({d.by}, {whenText(d.at)})</span></div>
        ))}
      </dd>
    </dl>
  );
}

/** The one line that says what signing waits on, or that nothing does. */
function Readiness({ view, onValidator }: { view: PlanView; onValidator: () => void }) {
  const pending = view.deviations_pending;
  let line: ReactNode;
  if (view.artifact.status === "STALE") line = <>Signing waits: the inputs or the brief changed since this plan; bring it up to date.</>;
  else if (view.blocking > 0) {
    line = <>Signing waits: {view.blocking} open violation{view.blocking === 1 ? "" : "s"} on{" "}
      <button type="button" className="link-btn" onClick={onValidator} data-testid="go-validator">the live validator</button>.</>;
  } else if (view.signed && pending > 0) line = <>{pending} deviation{pending === 1 ? "" : "s"} wait{pending === 1 ? "s" : ""} for the MIDD lead&apos;s signature.</>;
  else if (nothingToSign(view)) line = <>Signed. The plan changed since without a deviation: nothing waits for a signature.</>;
  else if (view.signed) line = <>Signed: nothing waits for a signature. The campaign starts on Run.</>;
  else line = <>Ready to sign: the validator has nothing open.</>;
  return <p className="map-readiness" data-testid="map-readiness">{line}</p>;
}

export function SignPanel({ projectId, view, review, readOnly, abilities, apply, run, showValidator, notice }: {
  projectId: string; view: PlanView; review: ReviewPage | null;
  /** the plan's edits are not offered (a viewer or QA, or a member who does not own the project) */
  readOnly: boolean;
  abilities: Abilities; apply: Apply; run: Run; showValidator: () => void;
  /** the page's last change that went through, in words (a rebase, a study put back) */
  notice?: string | null;
}) {
  const [note, setNote] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  // the manifestation the signature answered with, in this session; after a reload the approval says who and when
  const [signature, setSignature] = useState<Schema<"SignatureView"> | null>(null);
  const state = mapState(view);
  const signed = Boolean(view.signed);
  const pending = pendingDeviations(view);
  const block = signBlock(view);
  const signer = mapSigner(view);
  const mapVersion = view.map?.map_version ?? view.map?.version;
  const stale = view.artifact.status === "STALE";
  const mayAsk = !signed || pending.length > 0;          // something waits for a signature (or will, once unblocked)

  return (
    <section className="panel" aria-labelledby="signature-title" data-testid="plan-signature">
      <div className="panel-head">
        <h2 id="signature-title">Model plan v{view.artifact.version} · the signature</h2>
        <span className="grow" />
        <span className={`chip ${STATE_CHIP[state]}`} data-testid="map-status" data-state={state}>
          {state === "draft" ? "Draft: not signed yet" : state === "signed" ? `Signed: MAP v${mapVersion}` : "Changed since signing"}
        </span>
      </div>
      <div className="panel-body">
        <Readiness view={view} onValidator={showValidator} />
        {stale && (
          <div className="banner warn" data-testid="plan-stale">
            The inputs changed since this plan ({view.artifact.stale_reasons.join("; ")}).
            {!readOnly && <button className="btn tiny ml-8" onClick={() => apply(() => planApi.rebase(projectId), "Plan brought up to date; your choices kept.")}>
              Bring it up to date</button>}
          </div>
        )}
        {nothingToSign(view) && (
          <div className="banner info" data-testid="map-nothing-to-sign">
            The signed MAP v{mapVersion} is out of date ({view.map?.stale_reasons.join("; ") || "the plan changed"}), but the change
            is no deviation (the canvas layout), so there is nothing to sign: the API refuses a new signature until a change
            to the plan itself is made. The signed MAP v{mapVersion} stands for Run.
          </div>
        )}
        {readOnly && (
          <div className="banner warn mb-8" data-testid="plan-read-only">
            You can read this plan. Changing it is its owner&apos;s; signing it is the MIDD lead&apos;s (the reviewer role).</div>
        )}
        {signed && (
          <p className="muted fs-13" data-testid="map-signed">
            MAP v{mapVersion} signed{signer ? ` by ${signer.printed_name || signer.by} on ${whenText(signer.at)} (${signer.meaning})` : ""}
            {signature ? `: ${signature.manifestation}` : ""} · {view.map?.map_sha256.slice(0, 12)}
            {view.map?.supersedes ? " · supersedes the earlier version" : ""}</p>
        )}
        {signed && pending.length > 0 && (
          <div className="banner warn mt-8" data-testid="deviations-pending">
            <strong>MAP deviations pending signature (ICH M15).</strong> They apply to campaigns once the MIDD
            lead signs them into a new MAP version; until then the signed MAP stands.
            <ul className="plain mt-6">
              {pending.map((d, i) => <li key={i}><code>{d.target}</code> {d.change} — {d.reason}</li>)}
            </ul>
          </div>
        )}
        <div className="map-sign">
          <div>
            <h3 className="mt-0">What you are signing</h3>
            <WhatYouSign view={view} review={review} />
          </div>
          <div className="map-sign-act">
            <p className="m-0 fs-13" data-testid="map-meaning">
              <strong>Meaning: Approved.</strong>{" "}
              {signed && pending.length
                ? <>You approve these deviations into a new MAP version that supersedes MAP v{mapVersion}; campaigns then run under it.</>
                : <>You approve this model analysis plan: the campaign runs under it and is judged by its criteria, and every later
                  change is a deviation signed again.</>}
              {" "}Your identity provider asks you to confirm it is you; your name, the time, this meaning and the MAP&apos;s hash are
              recorded (21 CFR Part 11).
            </p>
            {offered(abilities.sign) ? (
              <div className="row mt-8">
                <input placeholder="signature note" aria-label="signature note" value={note} onChange={(e) => setNote(e.target.value)}
                       className="flex-1 minw-140" />
                <Button className="btn primary" disabled={block !== null} why={block} hint data-testid="approve-and-sign"
                        title={block ? undefined : "generate the MAP from this plan and sign it (MIDD lead)"}
                        onClick={async () => {
                          const done = pending.length ? `Deviations signed into a new MAP version superseding v${mapVersion}.`
                            : "MAP generated from the plan and signed.";
                          const { data, problem } = await run(() => planApi.sign(projectId, note), PLAN_CHANGED);
                          if (data) { setSignature(data.signature); toast(done); setNote(""); }
                          setMessage(problem ? readinessText(problem) : done);
                          setFailed(Boolean(problem));
                        }}>
                  {signed && pending.length ? `Sign the deviation${pending.length === 1 ? "" : "s"} (${pending.length})` : "Approve and sign"}
                </Button>
              </div>
            ) : mayAsk ? (
              <p className="banner info mt-8 mb-0" data-testid="map-waiting-signer">Waiting for the MIDD lead&apos;s signature: a MIDD
                lead (the reviewer role) signs the MAP, the owner or a reviewer the project is shared with.</p>
            ) : null}
            <div className="row mt-8">
              {!readOnly && (
                <Button className="btn" disabled={!view.agents.enabled || view.running || signed}
                        why={signed ? "The plan is signed" : !view.agents.enabled ? "Agents are off on this server" : view.running && "A draft is already running"}
                        onClick={async () => {
                          const problem = await apply(() => planApi.draft(projectId));
                          setMessage(problem ?? `${upperFirst(agentName("A5"))} is drafting the rationale; proposals appear in the changes.`);
                          setFailed(Boolean(problem));
                        }}>
                  Draft with {agentName("A5")}</Button>
              )}
              {signed && view.map && pending.length === 0 && (
                <Link className="btn" href={screenHref(encodeURIComponent(projectId), "run")} data-testid="go-to-run">Go to Run</Link>
              )}
            </div>
            {signed && pending.length === 0 && !readOnly && (
              <p className="muted fs-12 m-4-0-0">A change now is a MAP deviation: it is recorded and
                waits for the MIDD lead&apos;s signature.</p>
            )}
          </div>
        </div>
        {message && <div className={`banner ${failed ? "err" : "ok"} mt-8`}>{message}</div>}
        {notice && notice !== message && <div className="banner ok mt-8">{notice}</div>}
      </div>
    </section>
  );
}
