import Link from "next/link";
import { Suspense } from "react";

import { DataRoom } from "@/components/dataroom/DataRoom";
import { Hero } from "@/components/kit";
import { ProjectReadOnlyNotice } from "@/components/kit/ReadOnlyNotice";
import { StepWaiting } from "@/components/kit/StepWaiting";
import { screenEyebrow } from "@/lib/screens";

/** Screen 1 of 3, the Data room (T92; plan 2026-11-21 v2 §5, §10): the client's delivery read, checked and laid out as the
 *  evidence report and the PK-Sim inputs, each value with its source; the question and the model risk (Start, retired into
 *  the room by T18c); the signed send to PK-Sim; and, once Inputs is reachable, the record of what was sent. The shell
 *  draws the three-step bar above it. "Export report" opens the printable report. */
export default async function DataRoomPage({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  const report = `/projects/${encodeURIComponent(projectId)}/dataroom/report?print=1`;
  return (
    <main>
      <Hero tone="inputs" size="slim" eyebrow={screenEyebrow("dataroom")} title="Data room"
            lede="The client's delivery, read and checked: every value with the file, page and line it came from, and what PK-Sim needs before the send."
            actions={<Link className="btn" href={report} target="_blank" rel="noopener" prefetch={false} data-testid="export-report">Export report</Link>} />
      <StepWaiting projectId={projectId} current="inputs" />
      {/* shared with the person to read: said once; the drop and Run are shown disabled and the room's other write
          controls are not drawn (UX-09, T92 role-true) */}
      <ProjectReadOnlyNotice projectId={projectId} />
      <Suspense fallback={<p className="muted">Opening the Data room…</p>}>
        <DataRoom projectId={projectId} />
      </Suspense>
    </main>
  );
}
