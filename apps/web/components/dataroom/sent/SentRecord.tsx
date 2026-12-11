"use client";

// T92: the Data room's "Sent to PK-Sim" record (owner, 2026-12-11, option (a)): what was sent, and Inputs' after-send
// parts as they are (Confirm and sign, the spot check, "Reveal for this check", the Delivery path, the release-model
// confirmation, corrections after the send). Placeholder until the record stream builds it: it points to Inputs, which
// still holds all of it.

import Link from "next/link";

export function SentRecord({ projectId }: { projectId: string; tab?: string | null }) {
  return (
    <div className="card" data-testid="sent-record">
      <p>What was sent to PK-Sim, and every correction after the send, is on{" "}
        <Link href={`/projects/${encodeURIComponent(projectId)}/inputs`} prefetch={false}>Inputs</Link> until this record holds it.</p>
    </div>
  );
}
