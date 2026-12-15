"use client";

// A brief value's source opened in the centre peek (kit/SourcePeek), which masks a blinded file's numbers (D-15) and opens
// a Data room file through the room (PD-02). The brief's cards and its lists (products, populations) share it (UX-03,
// ST-23: "The drug and the brief" and the model risk wrote the quote as a plain "source: quote" line under the card).

import { useState, type ReactNode } from "react";

import { SourcePeek, type PeekSource } from "@/components/kit/SourcePeek";
import type { Citation } from "@/lib/brief";

/** `open` shows a citation's source; `peek` is the dialog to draw while one is open. */
export function useCitationPeek(projectId: string): { open: (c: Citation) => void; peek: ReactNode } {
  const [focus, setFocus] = useState<PeekSource | null>(null);
  const open = (c: Citation) => setFocus({ doc_sha256: c.doc_sha256, page: c.page, quote: c.quote, title: c.source, locator: c.locator });
  return { open, peek: focus ? <SourcePeek projectId={projectId} source={focus} onClose={() => setFocus(null)} /> : null };
}
