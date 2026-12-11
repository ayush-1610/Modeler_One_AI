"use client";

// T92: the Data room's "Sent to PK-Sim" record (owner, 2026-12-11, option (a)): what was sent, then Inputs' workspace as
// it is, moved in: To do (corrections after the send), Compound, Products and dissolution (the release-model
// confirmation), Clinical studies (with their observed data and "Reveal for this check", D-15), Populations and
// individuals, Client files and the Delivery path (Confirm and sign, Part 11; the spot check). The same components with
// the same API calls as on Inputs: nothing is rewritten, and nothing of Inputs is left out (the owner, 2026-12-11: until
// the owner answers, its Simulation settings, the proposal's products, Model checks and Ask the client stay too). The room
// holds what would be drawn twice on its screen: the page's head, "Waiting on you" and the read-only notice.
//
// "Locked" is the page's word only (D2): the summary is read-only, and every change below is one of Inputs' own
// correction flows, with its reason and its signature where it has one; nothing on the server refuses a change after a
// send. When the record shows (D1) is the room's rail's rule; the record says "Not sent yet" until the first send, so the
// Delivery path, Confirm and sign and the spot check are never lost before it.

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { InputsWorkspace } from "@/components/inputs/InputsWorkspace";
import { StepBlocked } from "@/components/kit/StepBlocked";
import { roomHref } from "@/components/inputs/within";
import { offered, useAbilities } from "@/lib/abilities";
import { when } from "@/lib/dataroom";
import { useResource } from "@/lib/hooks";

const PUBLICATION = "/api/v1/projects/{project_id}/dataroom/publication" as const;
const STEPS = "/api/v1/projects/{project_id}/steps" as const;

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** What went to PK-Sim (the room's latest send: by, at, signed, what it wrote, the signature as printed), or that nothing
 *  has yet. Read-only. */
function SentSummary({ projectId, mayChange }: { projectId: string; mayChange: boolean }) {
  // the room's own read of its send (the send card's): one cache entry, read again when a send is made
  const sent = useResource(PUBLICATION, { project_id: projectId });
  const last = sent.data?.last ?? null;
  return (
    <section className="card sent-summary" data-testid="sent-summary" data-sent={sent.data ? (last ? "yes" : "no") : undefined}
             aria-labelledby="sent-summary-title">
      {sent.problem && <div className="banner err" role="alert">{sent.problem}</div>}
      {!sent.problem && !sent.data && <p className="muted m-0">Reading what was sent…</p>}
      {last && (
        <>
          <h3 className="mt-0" id="sent-summary-title">Sent to PK-Sim</h3>
          <p className="m-0" data-testid="sent-summary-line">
            Sent by <strong>{last.by}</strong> at {when(last.at)}, signed: {plural(last.evidence, "input")} and{" "}
            {plural(last.datasets, "observed dataset")} written.
          </p>
          {last.manifestation && <p className="muted fs-13 m-4-0-0" data-testid="sent-summary-signature">Signature: {last.manifestation}</p>}
          <p className="muted fs-13 m-4-0-0">This summary is read-only. Every change below is one of Inputs&apos; own corrections, with its
            reason, and its signature where it has one; the data go to PK-Sim again when the Data room&apos;s{" "}
            <Link href={roomHref(projectId, "scenarios")} prefetch={false}>send</Link> is made again.</p>
        </>
      )}
      {sent.data && !last && (
        <>
          <h3 className="mt-0" id="sent-summary-title">Not sent yet</h3>
          <p className="m-0" data-testid="sent-summary-line">Nothing has gone to PK-Sim. What is entered or confirmed below is used when the
            Data room&apos;s data is <Link href={roomHref(projectId, "scenarios")} prefetch={false}>sent</Link>.</p>
        </>
      )}
      {/* the room's notice says once that the project is read only (UX-09); here, why the record has no controls */}
      {!mayChange && <p className="muted fs-13 m-4-0-0" data-testid="sent-read-only">You read this record: only the project&apos;s owner
        corrects it.</p>}
    </section>
  );
}

export function SentRecord({ projectId, tab }: { projectId: string; tab?: string | null }) {
  const search = useSearchParams();
  const { change } = useAbilities(projectId);
  // Inputs' own strip while Start is not finished (UX-12, as on its page); the room's page already says what the step waits
  // on (StepWaiting) and that the project is read only (the notice), so those two are not drawn a second time here
  const start = useResource(STEPS, { project_id: projectId }, { select: (d) => d.steps.find((s) => s.step === "start")?.state ?? null });
  const waiting = start.data !== null && start.data !== "done";
  // when the record is shown at all (D1) is the room's rail's rule, kept there in one place
  return (
    <div className="sent-record" data-testid="sent-record">
      <SentSummary projectId={projectId} mayChange={offered(change)} />
      <InputsWorkspace projectId={projectId} within="room" mayWrite={offered(change)} initialTab={tab ?? search.get("tab") ?? undefined}
                       initialOnly={search.get("only") === "1"} initialStatus={search.get("status") ?? undefined}
                       steps={waiting ? <StepBlocked projectId={projectId} step="inputs" testId="inputs-start-not-done"
                                                     note="Nothing is sent to the model until it is." /> : undefined} />
    </div>
  );
}
