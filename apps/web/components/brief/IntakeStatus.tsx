"use client";

import type { BriefView } from "@/lib/brief";
import { intakeStopped } from "@/lib/start";

/** Who read the proposal for the brief (the owner, 2026-11-07: the model risk was left empty with no word why): the
 *  intake agent, or, when it is off or its last read did not finish, code and the ICH M15 rule alone. Drawn on Start and,
 *  since `/start` leads to the Data room, in the room's "The drug and the brief" (UX-25, parity v2 S6). It shows no
 *  value of the project's data: only the server's agent setting and the run's record. */
export function IntakeStatus({ view, testId }: { view: BriefView; testId: string }) {
  if (view.extraction_running) return null;
  const last = view.runs.find((r) => r.agent === "A1-proposal-intake");
  if (!view.agents.enabled) {
    return (
      <p className="start-notice muted" data-testid={testId}>
        The intake agent is off on this server ({view.agents.problem ?? "no model configured"}): code read the proposal
        and the FDA label, and the ICH M15 rule (UNVERIFIED) drafted the model risk. Each draft waits for you below.
      </p>
    );
  }
  if (last && last.status !== "COMPLETED") {
    // why it stopped, in plain words (the owner, 2026-11-22: it stopped with no word why), and what it still filled
    const error = typeof last.summary?.error === "string" ? last.summary.error : "";
    // the failure's kind, kept in the run's record (P21): what to fix is said from it, not from the error's words
    const failure = typeof last.summary?.failure === "string" ? last.summary.failure : "";
    const accepted = typeof last.summary?.accepted === "number" ? last.summary.accepted : 0;
    return (
      <p className="start-notice muted" data-testid={testId}>
        The intake agent&apos;s last read ({last.model}) did not finish: {intakeStopped(last.status, error, failure)}.
        {accepted > 0 ? ` It filled ${accepted} ${accepted === 1 ? "field" : "fields"}, each checked against its quote.` : ""}
        {" "}Code drafted what it left, and the ICH M15 rule (UNVERIFIED) the model risk if it had none.
      </p>
    );
  }
  return null;
}
