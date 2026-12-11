"use client";

// The archived notice on the three screens (T92): it was drawn only on the Overview, Members and Settings
// (`ProjectNotices`), so a person working in the Data room, on the MAP or on Run of an archived project was never told.
// The archive itself is the project list's answer (`GET /projects` carries `archived`; `GET /projects/{id}` does not);
// the API enforces it whatever the page shows. The read-only notice stays each screen's own (`ProjectReadOnlyNotice`).

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useResource } from "@/lib/hooks";
import { screenAt } from "@/lib/screens";

export function ScreenNotice() {
  const path = usePathname();
  const match = /^\/projects\/([^/]+)(\/.*)?$/.exec(path);
  const projectId = match && match[1] !== "start" ? decodeURIComponent(match[1]!) : null;
  const onScreen = projectId !== null && screenAt(match?.[2] ?? "") !== null;
  const read = useResource("/api/v1/projects", {}, {
    enabled: onScreen, select: (d) => d.projects.find((p) => p.id === projectId)?.archived ?? null,
  });
  const archived = read.data;
  if (!onScreen) return null;
  // a read that failed is named, never shown as "not archived" (UX-08; it was the Overview's, OV-06)
  if (read.problem) {
    return <div className="banner warn mb-16" role="status" data-testid="archived-unknown">
      Whether this project is archived could not be read ({read.problem}).</div>;
  }
  if (!archived) return null;
  const base = `/projects/${encodeURIComponent(projectId!)}`;
  return (
    <div className="banner warn mb-16" role="status" data-testid="project-archived-notice">
      <strong>Archived</strong> by {archived.by} on {archived.at.slice(0, 10)}: {archived.reason}.
      {" "}Nothing it holds was changed or erased. <Link href={`${base}/settings`}>Restore it in Settings</Link>.
    </div>
  );
}
