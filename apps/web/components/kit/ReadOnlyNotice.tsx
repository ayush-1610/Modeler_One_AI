"use client";

// The read-only cue (UX-09, H1 plan Task 6, audit R06 / C36): where a person may not change the project (shared with them
// to read, or a role that reads only), the page says so once, above its work, and its primary write buttons are shown
// disabled rather than offered and refused. Signing is never held back here: a reviewer the project is shared with still
// signs its plan on Review & sign. The reads are the API's own (`/me`'s roles, the members read's `you_change_it`), in the
// browser as Review & sign reads them; the API refuses a change whatever the page shows.

import type { DragEvent, ReactNode } from "react";

import { useResource } from "@/lib/hooks";
import { mayChange, type MayChange } from "@/lib/may-change";

/** Whether this person may change the project, and who does (the owner's name, when one is on record). */
export function useMayChange(projectId: string): { may: MayChange; ownerName: string | null } {
  const me = useResource("/api/v1/me", {}, { select: (d) => d.roles });
  const members = useResource("/api/v1/projects/{project_id}/members", { project_id: projectId });
  const may = mayChange(members.data, me.data, Boolean(me.problem || members.problem));
  return { may, ownerName: members.data?.owner_name ?? members.data?.owner ?? null };
}

export function ReadOnlyNotice({ ownerName }: { ownerName: string | null }) {
  return (
    <div className="banner info mb-16" role="status" data-testid="read-only-notice">
      <strong>Read only.</strong>{" "}
      {ownerName ? <>Shared with you to read: only the owner, <strong>{ownerName}</strong>, changes it.</>
        : <>Your role reads this project and does not change it.</>}
      {" "}A reviewer it is shared with still signs its plan on Review &amp; sign.
    </div>
  );
}

/** The notice, on a page whose person may not change the project; nothing otherwise (nor while the reads answer). */
export function ProjectReadOnlyNotice({ projectId }: { projectId: string }) {
  const { may, ownerName } = useMayChange(projectId);
  return may === "no" ? <ReadOnlyNotice ownerName={ownerName} /> : null;
}

// a file dropped on a held control is not taken (a drop zone's own handlers are below this one)
const refuseDrag = (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = "none"; };

/** A page's write controls, disabled together where the person may not change the project: a fieldset that draws no box
 *  (`display: contents`), so the controls keep their place, and is there whatever the answer, so the controls inside are
 *  never drawn again when it comes. "unknown" leaves them as they are. */
export function ReadOnlyControls({ projectId, children }: { projectId: string; children: ReactNode }) {
  const held = useMayChange(projectId).may === "no";
  return (
    <fieldset disabled={held} style={{ display: "contents" }} data-read-only={held ? "" : undefined}
              onDragOverCapture={held ? refuseDrag : undefined} onDropCapture={held ? refuseDrag : undefined}>
      {children}
    </fieldset>
  );
}
