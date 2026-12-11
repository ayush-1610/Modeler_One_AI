"use client";

// The Run screen's readiness line and "Start the campaign" (T92, Screen 3; owner decision D4: moved from the MAP's "Run
// the campaign", the same call, `POST /projects/{id}/campaigns` with the signed MAP's staged inputs). The MAP is read
// through `plan:view` (any member; `GET /plan` is a writer's and makes a default plan when there is none). The start is
// the owner's (`abilities.change`; the API's owner guard decides); it names the MAP version and the signer it runs and
// is held back, with the reason, while the MAP is missing, unsigned, waits on deviations or is out of date, or a
// campaign is under way. There is no signature here: the one signing path is `plan:sign` on the MAP (D3). After a start
// the screen shows the new campaign at its Run address.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { toast } from "@/components/kit/Toast";
import { useAbilities } from "@/lib/abilities";
import { useResource } from "@/lib/hooks";
import { runHref, startState } from "@/lib/run-plan";
import { screenHref } from "@/lib/screens";
import { startCampaign } from "@/lib/writes";

/** A signature's time as stored (ISO, UTC), shown the same on every screen and in every time zone. */
function when(at: string | null): string {
  if (!at) return "";
  const d = new Date(at);
  return Number.isNaN(d.getTime()) ? at : `${d.toISOString().slice(0, 10)} ${d.toISOString().slice(11, 16)} UTC`;
}

export function RunStart({ projectId, running }: { projectId: string; running: { id: string; status: string } | "unknown" | null }) {
  const plan = useResource("/api/v1/projects/{project_id}/plan:view", { project_id: projectId });
  const able = useAbilities(projectId);
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const state = startState(plan.data, plan.problem, running);
  const readOnly = able.change === false;
  const mapHref = screenHref(encodeURIComponent(projectId), "map");
  const signed = state.map
    ? <>MAP v{state.map.version} signed{state.map.signer ? <> by {state.map.signer}</> : null}{state.map.at ? <> on {when(state.map.at)}</> : null}</>
    : null;

  async function start() {
    if (!state.body) return;
    setBusy(true);
    setProblem(null);
    const started = await startCampaign(projectId, state.body);
    setBusy(false);
    if (!started.campaign_id) {
      setProblem(`The campaign did not start: ${started.error ?? "no campaign id returned"}`);
      return;
    }
    toast(`Campaign ${started.campaign_id} started.`);
    router.push(runHref(projectId, started.campaign_id));
  }

  return (
    <>
      {/* where the run stands: the MAP it would run, or what that waits on and where it is settled */}
      {state.waits === "loading" ? (
        <p className="muted" data-testid="run-readiness">Reading the MAP…</p>
      ) : state.waits === "map" ? (
        <p className="banner warn" data-testid="run-readiness">
          {state.why} <Link href={mapHref} prefetch={false}>Go to the MAP</Link>
        </p>
      ) : (
        <p className="banner ok" data-testid="run-readiness">
          {signed}{state.ready ? ": ready to run." : "."} <Link href={mapHref} prefetch={false}>Read it on the MAP</Link>
        </p>
      )}

      <section className="panel" data-testid="run-start-panel" aria-labelledby="run-start-title">
        <div className="panel-head"><h2 id="run-start-title">Start the campaign</h2><span className="grow" />
          <span className="muted fs-13">MS-01 · S0 → S7</span></div>
        <div className="panel-body">
          <p className="muted mt-0" data-testid="run-start-map">
            {signed ? <>Runs {signed}, on the inputs it staged: the stage loop builds the model on the OSP engine, simulates,
              scores it against the MAP&apos;s acceptance criteria, and passes or stops for a signed decision.</>
              : "Runs the MAP once the MIDD lead has signed it on the MAP."}
          </p>
          {/* a person who reads the project sees the control held, with one line saying who starts it (the owner,
              2026-12-11: controls disabled with the notice, as the old Run page's door) */}
          <div className="row gap-8 flex-wrap">
            <button type="button" className="btn primary" data-testid="run-start" disabled={readOnly || !state.ready || busy}
                    title={readOnly ? "Only the project's owner starts a campaign" : state.why ?? undefined} onClick={() => void start()}>
              {busy ? "Starting the campaign on the engine…" : "Start the campaign"}
            </button>
            {/* why it is held: a campaign under way here; what the MAP waits on is the line above, said once */}
            {!readOnly && state.waits === "campaign" && <span className="muted fs-13" data-testid="run-start-why">{state.why}</span>}
            {!readOnly && state.waits === "map" && <span className="muted fs-13" data-testid="run-start-why">Held until the MAP is
              signed and current: see above.</span>}
            {readOnly && (
              <span className="muted fs-13" data-testid="run-start-readonly">
                Only the project&apos;s owner{able.ownerName ? <>, {able.ownerName},</> : null} starts a campaign. You can follow
                it here.
              </span>
            )}
          </div>
          {problem && <div className="banner err mt-8" role="alert" data-testid="run-start-problem">{problem}</div>}
        </div>
      </section>
    </>
  );
}
