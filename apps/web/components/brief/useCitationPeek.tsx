"use client";

// A brief value's source opened in the centre peek (kit/SourcePeek), which masks a blinded file's numbers (D-15). The
// Data room's three brief cards share it (UX-03, ST-23: "The drug and the brief" and the model risk wrote the quote as a
// plain "source: quote" line under the card).

import { useState, type ReactNode } from "react";

import { SourcePeek, type PeekSource } from "@/components/kit/SourcePeek";
import type { Citation } from "@/lib/brief";
import { useResource } from "@/lib/hooks";

/** `open` shows a citation's source; `peek` is the dialog to draw while one is open. A quote from a file the project's
 *  library does not hold (a Data room file) shows its quote and where, not a stored page. */
export function useCitationPeek(projectId: string): { open: (c: Citation) => void; peek: ReactNode } {
  const docs = useResource("/api/v1/projects/{project_id}/documents", { project_id: projectId });
  const [focus, setFocus] = useState<PeekSource | null>(null);
  const open = (c: Citation) => setFocus(docs.data && !docs.data.documents.some((d) => d.sha256 === c.doc_sha256)
    ? { doc_sha256: null, page: c.page, quote: c.quote, title: c.source, locator: c.locator }
    : { doc_sha256: c.doc_sha256, page: c.page, quote: c.quote });
  return { open, peek: focus ? <SourcePeek projectId={projectId} source={focus} onClose={() => setFocus(null)} /> : null };
}
