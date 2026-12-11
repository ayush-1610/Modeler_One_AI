"use client";

// The campaign's waiting decision on its project's Run screen (T92, Screen 3): what stopped and why, in words, and "Open
// the decision" for the people who may take it (the API's `can_decide`: the project's owner, or a reviewer it is shared
// with); everyone else reads who decides it. The decision itself is the signed dialog the flash bar holds
// (EscalationPopup, step-up from the token). Kept general: each stop says its stage and its reason, so the fitting
// strategist's stop classes (FS-22) can say theirs here later. When the decision is taken elsewhere, the page is drawn
// again, so the campaign's status and its live refresh come back without a reload.

import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

import { OpenDecisionButton } from "@/components/campaign/OpenDecisionButton";
import { narrow } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import type { Escalation } from "@/lib/types";

const said = (code: string) => code.replace(/_/g, " ").toLowerCase();

export function EscalationBanner({ campaignId, status, stage }: { campaignId: string; status: string; stage: string }) {
  const router = useRouter();
  const live = useResource("/api/v1/escalations", {}, { poll: () => true, interval: 5000 });
  const waiting = (live.data?.escalations ?? []).map((e) => narrow<Escalation>(e)).filter((e) => e.campaignId === campaignId);
  // drawn again when the decision leaves the list (taken here or elsewhere), and once when the campaign was drawn as
  // waiting but its decision is already gone (taken between the page's read and this one); never in a loop
  const had = useRef(false);
  const checked = useRef(false);
  useEffect(() => {
    if (waiting.length) had.current = true;
    else if (live.data && (had.current || !checked.current)) {
      had.current = false;
      checked.current = true;
      router.refresh();
    }
  }, [waiting.length, live.data, router]);

  if (waiting.length === 0) {
    if (status !== "ESCALATED") return null;
    return (
      <div className="banner warn mb-14" role="status" data-testid="run-escalation">
        <strong>Stage {stage} stopped for a decision.</strong>{" "}
        {live.problem ? <>The open decisions could not be read: {live.problem}</>
          : live.data ? "Its decision is not listed: it may have just been taken; this page reads it again."
          : "Reading the decision…"}
      </div>
    );
  }
  const mayDecide = waiting.some((e) => e.can_decide);
  return (
    <div className="banner warn mb-14" role="status" data-testid="run-escalation">
      {waiting.map((e) => (
        <p key={e.id} className="m-0">
          <strong>Stage {e.stage} waits on a decision: {said(e.reasonCode)}.</strong> {e.evidence}
        </p>
      ))}
      <div className="row gap-8 mt-8 flex-wrap">
        {mayDecide ? <OpenDecisionButton campaignId={campaignId} />
          : <span className="muted" data-testid="run-escalation-who">The project&apos;s owner, or a reviewer it is shared with,
              decides it, with a signature (Part 11).</span>}
      </div>
    </div>
  );
}
