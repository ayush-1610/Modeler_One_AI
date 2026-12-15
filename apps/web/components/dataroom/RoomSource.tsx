"use client";

// A source cited from a Data room file, inside the source peek (PD-02): a value the room sent keeps its file's content id
// and the place ("p1 line 10", "N3", "Summary!C4"), and that file is the room's, not a document of the library, so it is
// opened through the room's own file routes, at its place, as the room's source drawer draws it. The routes refuse a file
// D-15 withholds, with the reason, which is what the person then reads.

import type { ReactNode } from "react";

import { LinesView, PageView } from "@/components/dataroom/SourceDrawer";
import type { PeekSource } from "@/components/kit/SourcePeek";
import { baseName, lineOfPlace, partOfPlace, type Chip } from "@/lib/dataroom";
import { useResource } from "@/lib/hooks";

export function RoomSource({ projectId, source, otherwise }: {
  projectId: string; source: PeekSource & { doc_sha256: string };
  /** what to show when the room does not serve the file, given why */
  otherwise: (why: string) => ReactNode;
}) {
  const params = { project_id: projectId, sha256: source.doc_sha256 };
  const file = useResource("/api/v1/projects/{project_id}/dataroom/files/{sha256}", params);
  const part = file.data ? partOfPlace(source.locator, source.page, file.data) : null;
  const lines = useResource("/api/v1/projects/{project_id}/dataroom/files/{sha256}/parts/{part}", { ...params, part: part ?? "" },
                            { enabled: part !== null });
  if (file.problem) return <>{otherwise(file.problem)}</>;
  const problem = lines.problem ?? (file.data && part === null ? "The file holds nothing that could be read." : null);
  if (problem) return <div className="banner err" role="alert">{problem}</div>;
  if (!file.data || part === null || !lines.data) return <p className="muted">Opening the file…</p>;
  const at = lineOfPlace(source.locator, source.quote, lines.data.lines);
  const page = /^p(\d+)$/.exec(part)?.[1];
  const chip: Chip = { file: file.data.path, sha256: source.doc_sha256, part, line: at?.line ?? 0, cell: at?.cell ?? null,
                       text: source.quote ?? "", box: null, ref: "" };
  return (
    <div data-testid="room-source">
      <div className="peek-bar"><span className="peek-file">{baseName(file.data.path)}</span></div>
      {source.quote && <blockquote className="peek-quote"><mark>{source.quote}</mark></blockquote>}
      {!at && <p className="muted">The exact place is not recorded: the {page ? "page" : "start of the file"} is shown.</p>}
      {page ? <PageView projectId={projectId} chip={chip} page={Number(page)} /> : <LinesView projectId={projectId} chip={chip} />}
    </div>
  );
}
