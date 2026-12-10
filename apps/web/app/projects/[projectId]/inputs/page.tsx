import Link from "next/link";
import { redirect } from "next/navigation";

import { InputsWorkspace } from "@/components/inputs/InputsWorkspace";
import { ProjectReadOnlyNotice } from "@/components/kit/ReadOnlyNotice";
import { StepWaiting } from "@/components/kit/StepWaiting";
import { getSteps, STEP_ROUTES } from "@/lib/pipeline";
import { Icon } from "@/components/kit/icons";
import { serverGet } from "@/lib/api";

/** Step 2 · Inputs (redesign §3.2), in place of P2–P4's per-item acceptance: one workspace, its areas in a bar that stays
 *  in view (To do, the five data areas, Client files: plan 2026-11-14 slice 1). `?tab=studies` opens an area (the project
 *  page's "Add data"); `todo` and `files` too; `only=1` shows only what needs the person and `status=` narrows To do to a
 *  status word (slice 2: the page writes all three as they change). The step bar scrolls away with the page here.
 *
 *  Start's lock is on sending to the model, not on Inputs (the owner's D4, 2026-11-27; plan 2026-11-27-one-way-in step
 *  5, replacing decision 7 of 2026-10-29): Inputs opens while Start waits on the person, with a banner that says what
 *  Start still needs and that nothing is sent to the model until it is finished. */
export default async function InputsPage({ params, searchParams }: {
  params: Promise<{ projectId: string }>; searchParams: Promise<{ tab?: string; only?: string; status?: string }>;
}) {
  const { projectId } = await params;
  const { tab, only, status } = await searchParams;
  // T18c (option b): Inputs is the record page after the send. Before anything is sent or entered, its pre-send parts (To do,
  // Simulation settings, the populations of Individuals) are the Data room's: those addresses go there, with ?only= and ?status=
  if (!tab || tab === "todo" || tab === "settings" || tab === "individuals") {
    const held = (await serverGet("/api/v1/projects/{project_id}/inputs", { project_id: projectId })).data;
    // files given to Inputs' Delivery are also "in use": the record page keeps them
    const files = (await serverGet("/api/v1/projects/{project_id}/client-data", { project_id: projectId })).data;
    // and Start is not finished: a project past Start keeps its Inputs-only work (missing values, delivery) on this page
    const startOpen = ((await getSteps(projectId)).data?.find((s) => s.step === "start")?.state ?? "done") !== "done";
    if (startOpen && held && files && held.records.length === 0 && held.studies.length === 0 && (files.files?.length ?? 0) === 0) {
      const q = new URLSearchParams();
      if (tab === "settings") q.set("section", "settings");
      else if (tab === "individuals") q.set("section", "question");
      if (only) q.set("only", only);
      if (status) q.set("status", status);
      redirect(`/projects/${encodeURIComponent(projectId)}/dataroom${q.size ? `?${q}` : ""}`);
    }
  }
  const steps = (await getSteps(projectId)).data;
  const start = steps?.find((s) => s.step === "start");
  const waiting = start !== undefined && start.state !== "done";
  return (
    <main>
      <InputsWorkspace projectId={projectId} initialTab={tab} initialOnly={only === "1"} initialStatus={status}
                       steps={(
                         <>
                           <StepWaiting projectId={projectId} current="inputs" />
                           {/* shared with the person to read: said once, and "Add data" is shown disabled (UX-09) */}
                           <ProjectReadOnlyNotice projectId={projectId} />
                          {waiting && (
                            // the data can be gathered and confirmed now; it is sent to the model once Start is finished (D4)
                            <div className="banner warn" role="status" data-testid="inputs-start-not-done">
                              <Icon name="alert" /> Start is not finished ({start.reasons.length} left): {start.reasons.join(" · ")}.
                              {" "}Nothing is sent to the model until it is.{" "}
                              <Link href={STEP_ROUTES.start(projectId)} prefetch={false} data-testid="inputs-finish-start">Finish Start</Link>.
                            </div>
                          )}
                         </>
                       )} />
    </main>
  );
}
